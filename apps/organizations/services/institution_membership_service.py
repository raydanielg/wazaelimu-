from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.identity.services.utils import random_token, secret_digest
from apps.organizations.adapters.access_control.module_03_adapter import (
    Module03AccessControlAdapter,
)
from apps.organizations.adapters.identity.module_02_adapter import Module02IdentityAdapter
from apps.organizations.constants import INSTITUTION_ROLE_BY_MEMBERSHIP
from apps.organizations.exceptions import (
    OrganizationConflictError,
    OrganizationNotFound,
    OrganizationPermissionDenied,
    OrganizationValidationError,
)
from apps.organizations.models import InstitutionMembership, InstitutionOwnershipTransfer
from apps.organizations.services.organization_audit_service import OrganizationAuditService


class InstitutionMembershipService:
    def __init__(self):
        self.access = Module03AccessControlAdapter()
        self.identity = Module02IdentityAdapter()
        self.audit = OrganizationAuditService()

    def active_membership(self, user, institution, types=None):
        queryset = InstitutionMembership.objects.filter(
            user=user, institution=institution, status="active"
        )
        if types:
            queryset = queryset.filter(membership_type__in=types)
        return queryset.first()

    def create_membership(
        self,
        institution,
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
        if (
            institution.operational_status != "active"
            or institution.organization.operational_status != "active"
        ):
            raise OrganizationConflictError(
                "Membership can only be activated for an active institution and organization."
            )
        if membership_type not in INSTITUTION_ROLE_BY_MEMBERSHIP:
            raise OrganizationValidationError("Unsupported institution membership type.")
        try:
            with transaction.atomic():
                duplicate = (
                    InstitutionMembership.objects.select_for_update()
                    .filter(
                        institution=institution,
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
                        "A live membership already exists for this user and institution."
                    )
                membership = InstitutionMembership.objects.create(
                    institution=institution,
                    user=user,
                    membership_type=membership_type,
                    status="active",
                    invited_by=invited_by,
                    accepted_at=timezone.now(),
                    valid_from=valid_from or timezone.now(),
                    valid_until=valid_until,
                )
                assignment = self.access.assign_scoped_role(
                    user,
                    INSTITUTION_ROLE_BY_MEMBERSHIP[membership_type],
                    "institution",
                    institution.id,
                    reason=reason or "institution membership accepted",
                    system_source="module06.institution_membership",
                )
                membership.rbac_assignment_reference = assignment.id
                membership.save(update_fields=("rbac_assignment_reference", "updated_at"))
                self.audit.record(
                    "institution.membership_accepted",
                    actor=invited_by,
                    subject_user=user,
                    obj=membership,
                    organization=institution.organization,
                    institution=institution,
                    new_state={"status": "active", "membership_type": membership_type},
                )
                return membership
        except IntegrityError as exc:
            raise OrganizationConflictError(
                "A live membership already exists for this user and institution."
            ) from exc

    def suspend(self, actor, membership, *, reason="", context=None):
        institution = membership.institution
        if not self.access.has_scoped_permission(
            actor, "institutions.members.manage", "institution", institution.id, context
        ):
            raise OrganizationPermissionDenied(
                "Institution membership management permission is required."
            )
        with transaction.atomic():
            membership = InstitutionMembership.objects.select_for_update().get(pk=membership.pk)
            if membership.status != "active":
                raise OrganizationConflictError("Only active memberships can be suspended.")
            previous = membership.status
            membership.status = "suspended"
            membership.save(update_fields=("status", "updated_at"))
            self.access.revoke_assignment(
                membership.rbac_assignment_reference,
                reason=reason or "membership suspended",
                system_source="module06.institution_membership",
            )
            self.audit.record(
                "institution.membership_suspended",
                actor=actor,
                subject_user=membership.user,
                obj=membership,
                organization=institution.organization,
                institution=institution,
                previous_state={"status": previous},
                new_state={"status": "suspended"},
                reason=reason,
            )
            return membership

    def revoke(self, actor, membership, *, reason="", context=None):
        institution = membership.institution
        if not self.access.has_scoped_permission(
            actor, "institutions.members.revoke", "institution", institution.id, context
        ):
            raise OrganizationPermissionDenied(
                "Institution membership revocation permission is required."
            )
        if actor.id == membership.user_id:
            raise OrganizationPermissionDenied(
                "Use account-level resignation rather than privileged self-revocation."
            )
        with transaction.atomic():
            membership = (
                InstitutionMembership.objects.select_for_update()
                .select_related("institution", "institution__organization", "user")
                .get(pk=membership.pk)
            )
            if membership.status in {"revoked", "expired", "rejected"}:
                return membership
            if membership.membership_type == "institution_owner" and membership.status == "active":
                remaining = (
                    InstitutionMembership.objects.filter(
                        institution=institution,
                        membership_type="institution_owner",
                        status="active",
                    )
                    .exclude(pk=membership.pk)
                    .count()
                )
                if remaining == 0:
                    raise OrganizationConflictError(
                        "The last active institution owner cannot be removed without an approved replacement."
                    )
            previous = membership.status
            membership.status = "revoked"
            membership.revoked_at = timezone.now()
            membership.revoked_by = actor
            membership.save(update_fields=("status", "revoked_at", "revoked_by", "updated_at"))
            self.access.revoke_assignment(
                membership.rbac_assignment_reference,
                reason=reason or "membership revoked",
                system_source="module06.institution_membership",
            )
            self.audit.record(
                "institution.membership_revoked",
                actor=actor,
                subject_user=membership.user,
                obj=membership,
                organization=institution.organization,
                institution=institution,
                previous_state={"status": previous},
                new_state={"status": "revoked"},
                reason=reason,
            )
            return membership

    def change_type(self, actor, membership, membership_type, *, context=None):
        institution = membership.institution
        if not self.access.has_scoped_permission(
            actor, "institutions.members.manage", "institution", institution.id, context
        ):
            raise OrganizationPermissionDenied(
                "Organization membership management permission is required."
            )
        if (
            membership_type not in INSTITUTION_ROLE_BY_MEMBERSHIP
            or membership_type == "institution_owner"
        ):
            raise OrganizationValidationError(
                "Unsupported membership type for direct change; ownership requires the ownership-transfer workflow."
            )
        with transaction.atomic():
            membership = InstitutionMembership.objects.select_for_update().get(pk=membership.pk)
            if membership.status != "active":
                raise OrganizationConflictError("Only active memberships can change type.")
            if membership.membership_type == "institution_owner":
                raise OrganizationPermissionDenied(
                    "Institution ownership cannot be changed outside the ownership-transfer workflow."
                )
            if membership.membership_type == membership_type:
                return membership
            previous = membership.membership_type
            self.access.revoke_assignment(
                membership.rbac_assignment_reference,
                reason="institution membership type changed",
                system_source="module06.institution_membership",
            )
            assignment = self.access.assign_scoped_role(
                membership.user,
                INSTITUTION_ROLE_BY_MEMBERSHIP[membership_type],
                "institution",
                institution.id,
                reason="institution membership type changed",
                system_source="module06.institution_membership",
            )
            membership.membership_type = membership_type
            membership.rbac_assignment_reference = assignment.id
            membership.save(
                update_fields=("membership_type", "rbac_assignment_reference", "updated_at")
            )
            self.audit.record(
                "institution.membership_type_changed",
                actor=actor,
                subject_user=membership.user,
                obj=membership,
                organization=institution.organization,
                institution=institution,
                previous_state={"membership_type": previous},
                new_state={"membership_type": membership_type},
            )
            return membership

    def reinstate(self, actor, membership, *, context=None):
        institution = membership.institution
        if not self.access.has_scoped_permission(
            actor, "institutions.members.manage", "institution", institution.id, context
        ):
            raise OrganizationPermissionDenied(
                "Organization membership management permission is required."
            )
        self.identity.requires_verified_identity(membership.user)
        if (
            institution.operational_status != "active"
            or institution.organization.operational_status != "active"
        ):
            raise OrganizationConflictError(
                "The institution and parent organization must be active before reinstating membership."
            )
        with transaction.atomic():
            membership = InstitutionMembership.objects.select_for_update().get(pk=membership.pk)
            if membership.status != "suspended":
                raise OrganizationConflictError("Only suspended memberships can be reinstated.")
            membership.status = "active"
            assignment = self.access.assign_scoped_role(
                membership.user,
                INSTITUTION_ROLE_BY_MEMBERSHIP[membership.membership_type],
                "institution",
                institution.id,
                reason="institution membership reinstated",
                system_source="module06.institution_membership",
            )
            membership.rbac_assignment_reference = assignment.id
            membership.save(update_fields=("status", "rbac_assignment_reference", "updated_at"))
            self.audit.record(
                "institution.membership_reinstated",
                actor=actor,
                subject_user=membership.user,
                obj=membership,
                organization=institution.organization,
                institution=institution,
                new_state={"status": "active"},
            )
            return membership

    def decline_transfer(self, user, raw_token):
        transfer = (
            InstitutionOwnershipTransfer.objects.select_related("target_membership")
            .filter(token_hash=secret_digest(raw_token or ""))
            .first()
        )
        if transfer is None:
            raise OrganizationNotFound("Ownership transfer invitation not found.")
        with transaction.atomic():
            transfer = InstitutionOwnershipTransfer.objects.select_for_update().get(pk=transfer.pk)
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
                "institution.ownership_transfer_declined",
                actor=user,
                subject_user=user,
                obj=transfer,
                organization=transfer.institution.organization,
                institution=transfer.institution,
                previous_state={"status": "pending_acceptance"},
                new_state={"status": "cancelled"},
            )
            return transfer

    def initiate_ownership_transfer(
        self, actor, institution, target_membership, *, reason="", context=None
    ):
        if not self.access.has_scoped_permission(
            actor, "institutions.manage_members", "institution", institution.id, context
        ):
            raise OrganizationPermissionDenied(
                "Institution ownership management permission is required."
            )
        owner = self.active_membership(actor, institution, ("institution_owner",))
        if owner is None:
            raise OrganizationPermissionDenied(
                "Only an active institution owner can initiate ownership transfer."
            )
        if (
            target_membership.institution_id != institution.id
            or target_membership.status != "active"
        ):
            raise OrganizationValidationError(
                "Ownership can only transfer to an active member of this institution."
            )
        if target_membership.user_id == actor.id:
            raise OrganizationValidationError("Ownership is already held by this user.")
        self.identity.requires_verified_identity(target_membership.user)
        raw_token = random_token(48)
        with transaction.atomic():
            transfer = InstitutionOwnershipTransfer.objects.create(
                institution=institution,
                current_owner_membership=owner,
                target_membership=target_membership,
                initiated_by=actor,
                token_hash=secret_digest(raw_token),
                expires_at=timezone.now() + timedelta(hours=72),
                reason=reason[:1000],
            )
            self.audit.record(
                "institution.ownership_transfer_initiated",
                actor=actor,
                subject_user=target_membership.user,
                obj=transfer,
                organization=institution.organization,
                institution=institution,
                reason=reason,
            )
            return transfer, raw_token

    def accept_ownership_transfer(self, user, raw_token):
        transfer = (
            InstitutionOwnershipTransfer.objects.select_related(
                "institution",
                "institution__organization",
                "target_membership",
                "current_owner_membership",
            )
            .filter(token_hash=secret_digest(raw_token or ""))
            .first()
        )
        if transfer is None:
            raise OrganizationNotFound("Ownership transfer invitation not found.")
        with transaction.atomic():
            transfer = InstitutionOwnershipTransfer.objects.select_for_update().get(pk=transfer.pk)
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
            institution = transfer.institution
            if (
                institution.operational_status != "active"
                or institution.organization.operational_status != "active"
            ):
                raise OrganizationConflictError(
                    "Ownership cannot transfer while the institution is not active."
                )
            target = InstitutionMembership.objects.select_for_update().get(
                pk=transfer.target_membership_id
            )
            if target.status != "active":
                raise OrganizationConflictError("The nominated membership is no longer active.")
            old_owners = list(
                InstitutionMembership.objects.select_for_update().filter(
                    institution=institution,
                    membership_type="institution_owner",
                    status="active",
                )
            )
            if not old_owners:
                raise OrganizationConflictError("No current active institution owner was found.")
            for old in old_owners:
                self.access.revoke_assignment(
                    old.rbac_assignment_reference,
                    reason="institution ownership transferred",
                    system_source="module06.institution_ownership",
                )
                old.membership_type = "institution_admin"
                assignment = self.access.assign_scoped_role(
                    old.user,
                    INSTITUTION_ROLE_BY_MEMBERSHIP["institution_admin"],
                    "institution",
                    institution.id,
                    reason="former owner after ownership transfer",
                    system_source="module06.institution_ownership",
                )
                old.rbac_assignment_reference = assignment.id
                old.save(
                    update_fields=("membership_type", "rbac_assignment_reference", "updated_at")
                )
            self.access.revoke_assignment(
                target.rbac_assignment_reference,
                reason="institution ownership accepted",
                system_source="module06.institution_ownership",
            )
            target.membership_type = "institution_owner"
            assignment = self.access.assign_scoped_role(
                user,
                INSTITUTION_ROLE_BY_MEMBERSHIP["institution_owner"],
                "institution",
                institution.id,
                reason="institution ownership transfer accepted",
                system_source="module06.institution_ownership",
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
                "institution.ownership_transferred",
                actor=user,
                subject_user=user,
                obj=transfer,
                organization=institution.organization,
                institution=institution,
                new_state={"status": "accepted"},
            )
            return transfer
