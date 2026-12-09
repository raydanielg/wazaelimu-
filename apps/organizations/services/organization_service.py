from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.access_control.models import UserRoleAssignment
from apps.access_control.services.permission_cache_service import PermissionCacheService
from apps.access_control.services.role_assignment_service import RoleAssignmentService
from apps.organizations.adapters.access_control.module_03_adapter import (
    Module03AccessControlAdapter,
)
from apps.organizations.constants import ORGANIZATION_ROLE_BY_MEMBERSHIP
from apps.organizations.exceptions import (
    OrganizationConflictError,
    OrganizationPermissionDenied,
    OrganizationValidationError,
)
from apps.organizations.models import Organization, OrganizationStatusHistory
from apps.organizations.services.address_utils import audit_safe_value, upsert_address
from apps.organizations.services.organization_audit_service import OrganizationAuditService
from apps.organizations.services.status_transition_service import StatusTransitionService
from apps.organizations.services.validation_utils import full_clean_or_raise

EDITABLE_FIELDS = {
    "display_name",
    "organization_type",
    "description",
    "website_url",
    "country_code",
    "primary_address",
    "logo_asset_reference",
    "legal_name_reference",
    "slug",
}


def org_scope(organization):
    return {"type": "organization", "id": str(organization.id)}


class OrganizationService:
    def __init__(self):
        self.audit = OrganizationAuditService()
        self.transitions = StatusTransitionService()
        self.access = Module03AccessControlAdapter()

    def invalidate_summary(self, organization):
        transaction.on_commit(lambda: cache.delete(f"org-summary:{organization.id}"))

    def assert_operational(self, organization):
        if organization.operational_status in {"suspended", "deactivated", "closed"}:
            raise OrganizationConflictError(
                "This organization is not currently operational.",
                code="ORGANIZATION_NOT_OPERATIONAL",
                details={"operational_status": organization.operational_status},
            )

    def update(self, actor, organization, data, *, context=None):
        if not self.access.has_scoped_permission(
            actor, "organizations.update_own", "organization", organization.id, context
        ):
            raise OrganizationPermissionDenied("Organization update permission is required.")
        self.assert_operational(organization)
        forbidden = set(data) - EDITABLE_FIELDS
        if forbidden:
            raise OrganizationValidationError(
                "Unsupported or protected organization fields.",
                details={"fields": sorted(forbidden)},
            )
        with transaction.atomic():
            organization = Organization.objects.select_for_update().get(pk=organization.pk)
            data = dict(data)
            if "primary_address" in data:
                data["primary_address"] = upsert_address(
                    data["primary_address"], existing=organization.primary_address
                )
            previous = {
                field: audit_safe_value(getattr(organization, field))
                for field in EDITABLE_FIELDS
                if hasattr(organization, field)
            }
            for field, value in data.items():
                setattr(organization, field, value)
            organization.updated_by = actor
            full_clean_or_raise(organization, "Organization validation failed.")
            organization.save()
            self.invalidate_summary(organization)
            self.audit.record(
                "organization.updated",
                actor=actor,
                obj=organization,
                previous_state=previous,
                new_state={field: audit_safe_value(getattr(organization, field)) for field in data},
                metadata={"fields": sorted(data)},
            )
            return organization

    def _record_status(self, organization, actor, previous, target, reason_code="", reason=""):
        OrganizationStatusHistory.objects.create(
            organization=organization,
            actor=actor,
            previous_status=previous,
            new_status=target,
            reason_code=reason_code[:80],
            reason=reason[:1000],
        )
        self.audit.record(
            f"organization.{target}",
            actor=actor,
            obj=organization,
            previous_state={"operational_status": previous},
            new_state={"operational_status": target},
            reason_code=reason_code,
            reason=reason,
        )

    def _revoke_scoped_assignments(self, organization, reason):
        assignments = UserRoleAssignment.objects.filter(
            scope_type="organization", scope_id=organization.id, status="active"
        )
        service = RoleAssignmentService()
        user_ids = []
        for assignment in assignments:
            service.revoke_assignment_as_system(
                assignment, reason=reason, system_source="module06.organization_suspension"
            )
            user_ids.append(assignment.user_id)
        PermissionCacheService().invalidate_users(user_ids)

    def suspend(self, actor, organization, *, reason_code, reason="", context=None):
        if not self.access.has_permission(actor, "organizations.suspend", context):
            raise OrganizationPermissionDenied("Organization suspension permission is required.")
        with transaction.atomic():
            organization = Organization.objects.select_for_update().get(pk=organization.pk)
            self.transitions.validate("organization", organization.operational_status, "suspended")
            previous = organization.operational_status
            organization.operational_status = "suspended"
            organization.suspended_at = timezone.now()
            organization.suspended_by = actor
            organization.suspension_reason_code = reason_code[:80]
            organization.public_visibility = "hidden"
            organization.updated_by = actor
            organization.save()
            for membership in organization.memberships.filter(status="active"):
                membership.status = "suspended"
                membership.save(update_fields=("status", "updated_at"))
            self._revoke_scoped_assignments(organization, f"organization suspension {reason_code}")
            self._record_status(organization, actor, previous, "suspended", reason_code, reason)
            self.invalidate_summary(organization)
            return organization

    def restore(self, actor, organization, *, reason="", context=None):
        if not self.access.has_permission(actor, "organizations.restore", context):
            raise OrganizationPermissionDenied("Organization restoration permission is required.")
        with transaction.atomic():
            organization = Organization.objects.select_for_update().get(pk=organization.pk)
            if organization.operational_status != "suspended":
                raise OrganizationConflictError("Only suspended organizations can be restored.")
            if organization.application_status != "approved":
                raise OrganizationConflictError("Only approved organizations can be restored.")
            previous = organization.operational_status
            organization.operational_status = "active"
            organization.updated_by = actor
            organization.save(update_fields=("operational_status", "updated_by", "updated_at"))
            service = RoleAssignmentService()
            for membership in organization.memberships.filter(status="suspended").select_related(
                "user"
            ):
                membership.status = "active"
                membership.save(update_fields=("status", "updated_at"))
                role_code = ORGANIZATION_ROLE_BY_MEMBERSHIP.get(membership.membership_type)
                if role_code:
                    from apps.access_control.models import Role

                    role = Role.objects.filter(code=role_code, is_active=True).first()
                    if role:
                        assignment = service.assign_role_as_system(
                            membership.user,
                            role,
                            scope_type="organization",
                            scope_id=organization.id,
                            reason="organization restored",
                            system_source="module06.organization_restore",
                        )
                        membership.rbac_assignment_reference = assignment.id
                        membership.save(update_fields=("rbac_assignment_reference", "updated_at"))
            self._record_status(organization, actor, previous, "active", reason=reason)
            self.invalidate_summary(organization)
            return organization

    def close(self, actor, organization, *, reason_code, reason="", context=None):
        if not self.access.has_permission(actor, "organizations.admin.manage", context):
            raise OrganizationPermissionDenied(
                "Organization administration permission is required."
            )
        with transaction.atomic():
            organization = Organization.objects.select_for_update().get(pk=organization.pk)
            self.transitions.validate("organization", organization.operational_status, "closed")
            previous = organization.operational_status
            organization.operational_status = "closed"
            organization.public_visibility = "hidden"
            organization.updated_by = actor
            organization.save()
            self._revoke_scoped_assignments(organization, f"organization closed {reason_code}")
            self._record_status(organization, actor, previous, "closed", reason_code, reason)
            self.invalidate_summary(organization)
            return organization
