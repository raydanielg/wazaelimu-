from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.identity.services.utils import random_token, secret_digest
from apps.organizations.adapters.access_control.module_03_adapter import (
    Module03AccessControlAdapter,
)
from apps.organizations.adapters.identity.module_02_adapter import Module02IdentityAdapter
from apps.organizations.constants import ORGANIZATION_ROLE_BY_MEMBERSHIP
from apps.organizations.exceptions import (
    OrganizationConflictError,
    OrganizationNotFound,
    OrganizationPermissionDenied,
    OrganizationValidationError,
)
from apps.organizations.models import (
    OrganizationMembership,
    OrganizationOwnershipTransfer,
)
from apps.organizations.services.organization_audit_service import OrganizationAuditService
from apps.organizations.services.status_transition_service import StatusTransitionService


class OrganizationMembershipService:
    def __init__(self):
        self.access = Module03AccessControlAdapter()
        self.identity = Module02IdentityAdapter()
        self.audit = OrganizationAuditService()
        self.transitions = StatusTransitionService()

    def role_for_type(self, membership_type):
        from apps.access_control.models import Role

        role_code = ORGANIZATION_ROLE_BY_MEMBERSHIP.get(membership_type)
        role = Role.objects.filter(code=role_code, is_active=True, is_assignable=True).first()
        if role is None:
            raise OrganizationValidationError(
                "Required organization role template is unavailable; run bootstrap_organizations.",
                code="ORGANIZATION_RBAC_TEMPLATE_UNAVAILABLE",
                status_code=503,
            )
        return role

    def active_membership(self, user, organization, types=None):
        queryset = OrganizationMembership.objects.filter(
            user=user, organization=organization, status="active"
        )
        if types:
            queryset = queryset.filter(membership_type__in=types)
        return queryset.first()

    def create_membership(
        self,
        organization,
        user,
        membership_type,
        *,
        invited_by=None,
        invitation=None,
        reason="",
        valid_from=None,
        valid_until=None,
    ):
        self.identity.requires_verified_identity(user)
        if organization.operational_status != "active":
            raise OrganizationConflictError(
                "Membership can only be activated for an active organization."
            )
        if membership_type not in ORGANIZATION_ROLE_BY_MEMBERSHIP:
            raise OrganizationValidationError("Unsupported organization membership type.")
        try:
            with transaction.atomic():
                duplicate = (
                    OrganizationMembership.objects.select_for_update()
                    .filter(
                        organization=organization,
                        user=user,
                        status__in=(
                            "pending_invitation",
                            "pending_acceptance",
                            "active",
                            "suspended",
                        ),
                    )
                    .first()
                )
                if duplicate:
                    raise OrganizationConflictError(
                        "A live membership already exists for this user and organization."
                    )
                membership = OrganizationMembership.objects.create(
                    organization=organization,
                    user=user,
                    membership_type=membership_type,
                    status="active",
                    invited_by=invited_by,
                    joined_at=timezone.now(),
                    valid_from=valid_from or timezone.now(),
                    valid_until=valid_until,
                    invitation_reference=getattr(invitation, "id", None),
                    membership_reason=reason[:1000],
                )
                assignment = self.access.assign_scoped_role(
                    user,
                    ORGANIZATION_ROLE_BY_MEMBERSHIP[membership_type],
                    "organization",
                    organization.id,
                    reason=reason or "organization membership accepted",
                    system_source="module06.organization_membership",
                )
                membership.rbac_assignment_reference = assignment.id
                membership.save(update_fields=("rbac_assignment_reference", "updated_at"))
                self.audit.record(
                    "organization.membership_accepted",
                    actor=invited_by,
                    subject_user=user,
                    obj=membership,
                    organization=organization,
                    new_state={"status": "active", "membership_type": membership_type},
                )
                return membership
        except IntegrityError as exc:
            raise OrganizationConflictError(
                "A live membership already exists for this user and organization."
            ) from exc

    def suspend(self, actor, membership, *, reason="", context=None):
        organization = membership.organization
        if not self.access.has_scoped_permission(
            actor, "organizations.members.manage", "organization", organization.id, context
        ):
            raise OrganizationPermissionDenied(
                "Organization membership management permission is required."
            )
        with transaction.atomic():
            membership = OrganizationMembership.objects.select_for_update().get(pk=membership.pk)
            if membership.status != "active":
                raise OrganizationConflictError("Only active memberships can be suspended.")
            previous = membership.status
            membership.status = "suspended"
            membership.save(update_fields=("status", "updated_at"))
            self.access.revoke_assignment(
                membership.rbac_assignment_reference,
                reason=reason or "membership suspended",
                system_source="module06.organization_membership",
            )
            self.audit.record(
                "organization.membership_suspended",
                actor=actor,
                subject_user=membership.user,
                obj=membership,
                organization=organization,
                previous_state={"status": previous},
                new_state={"status": "suspended"},
                reason=reason,
            )
            return membership

    def revoke(self, actor, membership, *, reason="", context=None):
        organization = membership.organization
        if not self.access.has_scoped_permission(
            actor, "organizations.members.revoke", "organization", organization.id, context
        ):
            raise OrganizationPermissionDenied(
                "Organization membership revocation permission is required."
            )
        if actor.id == membership.user_id:
            raise OrganizationPermissionDenied(
                "Use account-level resignation rather than privileged self-revocation."
            )
        with transaction.atomic():
            membership = (
                OrganizationMembership.objects.select_for_update()
                .select_related("organization", "user")
                .get(pk=membership.pk)
            )
            if membership.status in {"revoked", "expired", "rejected"}:
                return membership
            if membership.membership_type == "owner" and membership.status == "active":
                remaining = (
                    OrganizationMembership.objects.filter(
                        organization=organization,
                        membership_type="owner",
                        status="active",
                    )
                    .exclude(pk=membership.pk)
                    .count()
                )
                if remaining == 0:
                    raise OrganizationConflictError(
                        "The last active organization owner cannot be removed without an approved replacement."
                    )
            previous = membership.status
            membership.status = "revoked"
            membership.revoked_at = timezone.now()
            membership.revoked_by = actor
            membership.save(update_fields=("status", "revoked_at", "revoked_by", "updated_at"))
            self.access.revoke_assignment(
                membership.rbac_assignment_reference,
                reason=reason or "membership revoked",
                system_source="module06.organization_membership",
            )
            self.audit.record(
                "organization.membership_revoked",
                actor=actor,
                subject_user=membership.user,
                obj=membership,
                organization=organization,
                previous_state={"status": previous},
                new_state={"status": "revoked"},
                reason=reason,
            )
            return membership

    def change_type(self, actor, membership, membership_type, *, context=None):
        organization = membership.organization
        if not self.access.has_scoped_permission(
            actor, "organizations.members.manage", "organization", organization.id, context
        ):
            raise OrganizationPermissionDenied(
                "Organization membership management permission is required."
            )
        if membership_type not in ORGANIZATION_ROLE_BY_MEMBERSHIP or membership_type == "owner":
            raise OrganizationValidationError(
                "Unsupported membership type for direct change; ownership requires the ownership-transfer workflow."
            )
        with transaction.atomic():
            membership = OrganizationMembership.objects.select_for_update().get(pk=membership.pk)
            if membership.status != "active":
                raise OrganizationConflictError("Only active memberships can change type.")
            if membership.membership_type == "owner":
                raise OrganizationPermissionDenied(
                    "Organization ownership cannot be changed outside the ownership-transfer workflow."
                )
            if membership.membership_type == membership_type:
                return membership
            previous = membership.membership_type
            self.access.revoke_assignment(
                membership.rbac_assignment_reference,
                reason="organization membership type changed",
                system_source="module06.organization_membership",
            )
            assignment = self.access.assign_scoped_role(
                membership.user,
                ORGANIZATION_ROLE_BY_MEMBERSHIP[membership_type],
                "organization",
                organization.id,
                reason="organization membership type changed",
                system_source="module06.organization_membership",
            )
            membership.membership_type = membership_type
            membership.rbac_assignment_reference = assignment.id
            membership.save(
                update_fields=("membership_type", "rbac_assignment_reference", "updated_at")
            )
            self.audit.record(
                "organization.membership_type_changed",
                actor=actor,
                subject_user=membership.user,
                obj=membership,
                organization=organization,
                previous_state={"membership_type": previous},
                new_state={"membership_type": membership_type},
            )
            return membership

    def reinstate(self, actor, membership, *, context=None):
        organization = membership.organization
        if not self.access.has_scoped_permission(
            actor, "organizations.members.manage", "organization", organization.id, context
        ):
            raise OrganizationPermissionDenied(
                "Organization membership management permission is required."
            )
        self.identity.requires_verified_identity(membership.user)
        if organization.operational_status != "active":
            raise OrganizationConflictError(
                "The organization must be active before reinstating membership."
            )
        with transaction.atomic():
            membership = OrganizationMembership.objects.select_for_update().get(pk=membership.pk)
            if membership.status != "suspended":
                raise OrganizationConflictError("Only suspended memberships can be reinstated.")
            membership.status = "active"
            assignment = self.access.assign_scoped_role(
                membership.user,
                ORGANIZATION_ROLE_BY_MEMBERSHIP[membership.membership_type],
                "organization",
                organization.id,
                reason="organization membership reinstated",
                system_source="module06.organization_membership",
            )
            membership.rbac_assignment_reference = assignment.id
            membership.save(update_fields=("status", "rbac_assignment_reference", "updated_at"))
            self.audit.record(
                "organization.membership_reinstated",
                actor=actor,
                subject_user=membership.user,
                obj=membership,
                organization=organization,
                new_state={"status": "active"},
            )
            return membership

    def decline_transfer(self, user, raw_token):
        transfer = (
            OrganizationOwnershipTransfer.objects.select_related("target_membership")
            .filter(token_hash=secret_digest(raw_token or ""))
            .first()
        )
        if transfer is None:
            raise OrganizationNotFound("Ownership transfer invitation not found.")
        with transaction.atomic():
            transfer = OrganizationOwnershipTransfer.objects.select_for_update().get(pk=transfer.pk)
            if transfer.target_membership.user_id != user.id:
                raise OrganizationPermissionDenied(
                    "Only the nominated member can decline ownership."
                )
            if transfer.status != "pending_acceptance":
                return transfer
            transfer.status = "cancelled"
            transfer.cancelled_at = timezone.now()
            transfer.save(update_fields=("status", "cancelled_at", "updated_at"))
            self.audit.record(
                "organization.ownership_transfer_declined",
                actor=user,
                subject_user=user,
                obj=transfer,
                organization=transfer.organization,
                previous_state={"status": "pending_acceptance"},
                new_state={"status": "cancelled"},
            )
            return transfer

    def initiate_ownership_transfer(
        self, actor, organization, target_membership, *, reason="", context=None
    ):
        if not self.access.has_scoped_permission(
            actor, "organizations.manage_ownership", "organization", organization.id, context
        ):
            raise OrganizationPermissionDenied(
                "Organization ownership transfer permission is required."
            )
        owner = self.active_membership(actor, organization, ("owner",))
        if owner is None:
            raise OrganizationPermissionDenied(
                "Only an active organization owner can initiate ownership transfer."
            )
        if (
            target_membership.organization_id != organization.id
            or target_membership.status != "active"
        ):
            raise OrganizationValidationError(
                "Ownership can only transfer to an active member of this organization."
            )
        if target_membership.user_id == actor.id:
            raise OrganizationValidationError("Ownership is already held by this user.")
        self.identity.requires_verified_identity(target_membership.user)
        raw_token = random_token(48)
        with transaction.atomic():
            transfer = OrganizationOwnershipTransfer.objects.create(
                organization=organization,
                current_owner_membership=owner,
                target_membership=target_membership,
                initiated_by=actor,
                token_hash=secret_digest(raw_token),
                expires_at=timezone.now() + timedelta(hours=72),
                reason=reason[:1000],
            )
            self.audit.record(
                "organization.ownership_transfer_initiated",
                actor=actor,
                subject_user=target_membership.user,
                obj=transfer,
                organization=organization,
                reason=reason,
            )
            return transfer, raw_token

    def accept_ownership_transfer(self, user, raw_token):
        token_hash = secret_digest(raw_token or "")
        transfer = (
            OrganizationOwnershipTransfer.objects.select_related(
                "organization",
                "target_membership",
                "target_membership__user",
                "current_owner_membership",
            )
            .filter(token_hash=token_hash)
            .first()
        )
        if transfer is None:
            raise OrganizationNotFound("Ownership transfer invitation not found.")
        with transaction.atomic():
            transfer = OrganizationOwnershipTransfer.objects.select_for_update().get(pk=transfer.pk)
            if transfer.status != "pending_acceptance":
                raise OrganizationConflictError("This ownership transfer is no longer active.")
            if transfer.expires_at <= timezone.now():
                transfer.status = "expired"
                transfer.save(update_fields=("status", "updated_at"))
                raise OrganizationConflictError("This ownership transfer has expired.")
            if transfer.target_membership.user_id != user.id:
                raise OrganizationPermissionDenied(
                    "Only the nominated member can accept ownership."
                )
            self.identity.requires_verified_identity(user)
            organization = transfer.organization
            if organization.operational_status != "active":
                raise OrganizationConflictError(
                    "Ownership cannot transfer while the organization is not active."
                )
            target = OrganizationMembership.objects.select_for_update().get(
                pk=transfer.target_membership_id
            )
            if target.status != "active":
                raise OrganizationConflictError("The nominated membership is no longer active.")
            old_owners = list(
                OrganizationMembership.objects.select_for_update().filter(
                    organization=organization,
                    membership_type="owner",
                    status="active",
                )
            )
            if not old_owners:
                raise OrganizationConflictError("No current active organization owner was found.")
            for old in old_owners:
                self.access.revoke_assignment(
                    old.rbac_assignment_reference,
                    reason="organization ownership transferred",
                    system_source="module06.organization_ownership",
                )
                old.membership_type = "organization_admin"
                assignment = self.access.assign_scoped_role(
                    old.user,
                    ORGANIZATION_ROLE_BY_MEMBERSHIP["organization_admin"],
                    "organization",
                    organization.id,
                    reason="former owner after ownership transfer",
                    system_source="module06.organization_ownership",
                )
                old.rbac_assignment_reference = assignment.id
                old.save(
                    update_fields=("membership_type", "rbac_assignment_reference", "updated_at")
                )
            self.access.revoke_assignment(
                target.rbac_assignment_reference,
                reason="organization ownership accepted",
                system_source="module06.organization_ownership",
            )
            target.membership_type = "owner"
            assignment = self.access.assign_scoped_role(
                user,
                ORGANIZATION_ROLE_BY_MEMBERSHIP["owner"],
                "organization",
                organization.id,
                reason="organization ownership transfer accepted",
                system_source="module06.organization_ownership",
            )
            target.rbac_assignment_reference = assignment.id
            target.save(
                update_fields=("membership_type", "rbac_assignment_reference", "updated_at")
            )
            transfer.status = "accepted"
            transfer.accepted_by = user
            transfer.accepted_at = timezone.now()
            transfer.save(update_fields=("status", "accepted_by", "accepted_at", "updated_at"))
            self.audit.record(
                "organization.ownership_transferred",
                actor=user,
                subject_user=user,
                obj=transfer,
                organization=organization,
                previous_state={"status": "pending_acceptance"},
                new_state={"status": "accepted"},
            )
            return transfer
