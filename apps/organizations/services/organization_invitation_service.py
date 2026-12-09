from datetime import timedelta

from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.identity.models import User
from apps.identity.services.utils import random_token, secret_digest
from apps.organizations.adapters.access_control.module_03_adapter import (
    Module03AccessControlAdapter,
)
from apps.organizations.adapters.notifications.module_07_adapter import Module07NotificationAdapter
from apps.organizations.constants import ORGANIZATION_MEMBERSHIP_TYPES
from apps.organizations.exceptions import (
    OrganizationConflictError,
    OrganizationNotFound,
    OrganizationPermissionDenied,
    OrganizationValidationError,
)
from apps.organizations.models import OrganizationInvitation, OrganizationMembership
from apps.organizations.policies import OrganizationPolicy
from apps.organizations.services.organization_audit_service import OrganizationAuditService
from apps.organizations.services.organization_membership_service import (
    OrganizationMembershipService,
)


def destination_hashes(user):
    values = []
    if getattr(user, "email", None):
        values.append(secret_digest(user.email.strip().lower()))
    if getattr(user, "phone_number", None):
        values.append(secret_digest(user.phone_number.strip()))
    return values


class OrganizationInvitationService:
    def __init__(self):
        self.access = Module03AccessControlAdapter()
        self.audit = OrganizationAuditService()
        self.memberships = OrganizationMembershipService()
        self.notifications = Module07NotificationAdapter()

    def enforce_rate_limit(self, actor, organization):
        key = f"org-invite-rate:{organization.id}:{actor.id}"
        if cache.add(key, 1, timeout=3600):
            return
        count = cache.incr(key)
        if count > 20:
            raise OrganizationValidationError(
                "Too many invitations were created. Please try later.",
                code="RATE_LIMITED",
                status_code=429,
            )

    def create(self, actor, organization, data, *, context=None):
        if not self.access.has_scoped_permission(
            actor, "organizations.members.invite", "organization", organization.id, context
        ):
            raise OrganizationPermissionDenied(
                "Organization member invitation permission is required."
            )
        if organization.operational_status != "active":
            raise OrganizationConflictError(
                "Invitations can only be created for an active organization."
            )
        self.enforce_rate_limit(actor, organization)
        membership_type = data.get("proposed_membership_type") or data.get("membership_type")
        if membership_type not in dict(ORGANIZATION_MEMBERSHIP_TYPES):
            raise OrganizationValidationError("Unsupported proposed organization membership type.")
        if membership_type == "owner":
            raise OrganizationPermissionDenied(
                "Organization ownership cannot be granted through an ordinary invitation."
            )
        invited_user = None
        if data.get("invited_user_id"):
            invited_user = User.objects.filter(id=data["invited_user_id"], is_active=True).first()
            if invited_user is None:
                raise OrganizationValidationError("The invited user was not found or is inactive.")
        destination = (
            data.get("destination_reference") or data.get("email") or data.get("phone_number") or ""
        ).strip()
        if invited_user is None and not destination:
            raise OrganizationValidationError(
                "An invited user or verified destination reference is required."
            )
        if (
            invited_user
            and OrganizationMembership.objects.filter(
                organization=organization,
                user=invited_user,
                status__in=("pending_invitation", "pending_acceptance", "active", "suspended"),
            ).exists()
        ):
            raise OrganizationConflictError(
                "A live membership already exists for this user and organization."
            )
        OrganizationInvitation.objects.filter(
            organization=organization,
            invited_user=invited_user,
            status="pending",
        ).update(status="revoked", revoked_at=timezone.now())
        raw_token = random_token(48)
        hours = int(OrganizationPolicy().configuration().get("invitation_expiry_hours", 72))
        with transaction.atomic():
            invitation = OrganizationInvitation.objects.create(
                organization=organization,
                invited_user=invited_user,
                destination_reference_hash=secret_digest(destination.lower())
                if destination
                else "",
                invitation_token_hash=secret_digest(raw_token),
                invited_by=actor,
                proposed_membership_type=membership_type,
                proposed_scope={"scope_type": "organization", "scope_id": str(organization.id)},
                expires_at=timezone.now() + timedelta(hours=hours),
            )
            self.audit.record(
                "organization.member_invited",
                actor=actor,
                subject_user=invited_user,
                obj=invitation,
                organization=organization,
                new_state={"membership_type": membership_type},
            )
        delivery = self.notifications.send_invitation(invitation, raw_token, "organization")
        return invitation, raw_token, delivery

    def decline(self, user, raw_token):
        invitation = (
            OrganizationInvitation.objects.select_related("invited_user", "organization")
            .filter(invitation_token_hash=secret_digest(raw_token or ""))
            .first()
        )
        if invitation is None:
            raise OrganizationNotFound("Invitation not found.")
        with transaction.atomic():
            invitation = OrganizationInvitation.objects.select_for_update().get(pk=invitation.pk)
            if invitation.invited_user_id and invitation.invited_user_id != user.id:
                raise OrganizationPermissionDenied(
                    "This invitation was issued for a different user."
                )
            if (
                invitation.destination_reference_hash
                and invitation.destination_reference_hash not in destination_hashes(user)
            ):
                raise OrganizationPermissionDenied(
                    "The authenticated identity does not match the invitation destination."
                )
            if invitation.status != "pending":
                return invitation
            invitation.status = "cancelled"
            invitation.save(update_fields=("status", "updated_at"))
            audit_kwargs = (
                {"organization": invitation.organization}
                if "organization" == "organization"
                else {
                    "organization": invitation.institution.organization,
                    "institution": invitation.institution,
                }
            )
            self.audit.record(
                "organization.invitation_declined",
                actor=user,
                subject_user=user,
                obj=invitation,
                previous_state={"status": "pending"},
                new_state={"status": "cancelled"},
                **audit_kwargs,
            )
            return invitation

    def revoke(self, actor, invitation, *, context=None):
        if not self.access.has_scoped_permission(
            actor,
            "organizations.members.manage",
            "organization",
            invitation.organization_id,
            context,
        ):
            raise OrganizationPermissionDenied(
                "Organization invitation management permission is required."
            )
        with transaction.atomic():
            invitation = OrganizationInvitation.objects.select_for_update().get(pk=invitation.pk)
            if invitation.status != "pending":
                return invitation
            invitation.status = "revoked"
            invitation.revoked_at = timezone.now()
            invitation.save(update_fields=("status", "revoked_at", "updated_at"))
            self.audit.record(
                "organization.invitation_revoked",
                actor=actor,
                subject_user=invitation.invited_user,
                obj=invitation,
                organization=invitation.organization,
            )
            return invitation

    def accept(self, user, raw_token):
        token_hash = secret_digest(raw_token or "")
        invitation = (
            OrganizationInvitation.objects.select_related("organization", "invited_user")
            .filter(invitation_token_hash=token_hash)
            .first()
        )
        if invitation is None:
            raise OrganizationNotFound("Invitation not found.")
        with transaction.atomic():
            invitation = (
                OrganizationInvitation.objects.select_for_update()
                .select_related("organization")
                .get(pk=invitation.pk)
            )
            if invitation.status != "pending":
                raise OrganizationConflictError("This invitation is no longer active.")
            if invitation.expires_at <= timezone.now():
                invitation.status = "expired"
                invitation.save(update_fields=("status", "updated_at"))
                raise OrganizationConflictError("This invitation has expired.")
            if invitation.organization.operational_status != "active":
                raise OrganizationConflictError("This organization is not accepting members.")
            if invitation.invited_user_id and invitation.invited_user_id != user.id:
                raise OrganizationPermissionDenied(
                    "This invitation was issued for a different user."
                )
            if (
                invitation.destination_reference_hash
                and invitation.destination_reference_hash not in destination_hashes(user)
            ):
                raise OrganizationPermissionDenied(
                    "The authenticated identity does not match the invitation destination."
                )
            membership = self.memberships.create_membership(
                invitation.organization,
                user,
                invitation.proposed_membership_type,
                invited_by=invitation.invited_by,
                invitation=invitation,
                reason="organization invitation accepted",
            )
            invitation.status = "accepted"
            invitation.accepted_at = timezone.now()
            invitation.invited_user = user
            invitation.save(update_fields=("status", "accepted_at", "invited_user", "updated_at"))
            self.audit.record(
                "organization.invitation_accepted",
                actor=user,
                subject_user=user,
                obj=invitation,
                organization=invitation.organization,
            )
            return membership
