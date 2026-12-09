from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.access_control.models import Role, UserRoleAssignment
from apps.access_control.services.role_assignment_service import RoleAssignmentService
from apps.organizations.adapters.access_control.module_03_adapter import (
    Module03AccessControlAdapter,
)
from apps.organizations.constants import INSTITUTION_ROLE_BY_MEMBERSHIP
from apps.organizations.exceptions import (
    OrganizationConflictError,
    OrganizationPermissionDenied,
    OrganizationValidationError,
)
from apps.organizations.models import Institution, InstitutionStatusHistory
from apps.organizations.services.address_utils import upsert_address
from apps.organizations.services.organization_audit_service import OrganizationAuditService
from apps.organizations.services.status_transition_service import StatusTransitionService
from apps.organizations.services.validation_utils import full_clean_or_raise

EDITABLE_FIELDS = {
    "name",
    "public_name",
    "institution_type",
    "description",
    "education_level_reference",
    "curriculum_reference",
    "country_code",
    "primary_address",
    "official_website",
    "public_contact_reference",
    "logo_asset_reference",
    "legal_entity",
}


class InstitutionService:
    def __init__(self):
        self.access = Module03AccessControlAdapter()
        self.audit = OrganizationAuditService()
        self.transitions = StatusTransitionService()

    def can_manage(self, actor, institution, permission="institutions.update_own", context=None):
        return self.access.has_scoped_permission(
            actor, permission, "institution", institution.id, context
        ) or self.access.has_scoped_permission(
            actor,
            "organizations.manage_institutions",
            "organization",
            institution.organization_id,
            context,
        )

    def assert_operational(self, institution):
        if institution.organization.operational_status != "active":
            raise OrganizationConflictError("The parent organization is not currently active.")
        if institution.operational_status in {"suspended", "deactivated", "closed"}:
            raise OrganizationConflictError("This institution is not currently operational.")

    def invalidate_summary(self, institution):
        transaction.on_commit(lambda: cache.delete(f"institution-summary:{institution.id}"))

    def update(self, actor, institution, data, *, context=None):
        if not self.can_manage(actor, institution, context=context):
            raise OrganizationPermissionDenied("Institution update permission is required.")
        self.assert_operational(institution)
        forbidden = set(data) - EDITABLE_FIELDS
        if forbidden:
            raise OrganizationValidationError(
                "Unsupported or protected institution fields.",
                details={"fields": sorted(forbidden)},
            )
        legal_entity = data.get("legal_entity")
        if legal_entity and legal_entity.organization_id != institution.organization_id:
            raise OrganizationValidationError(
                "The legal entity must belong to the parent organization."
            )
        with transaction.atomic():
            institution = (
                Institution.objects.select_for_update()
                .select_related("organization")
                .get(pk=institution.pk)
            )
            data = dict(data)
            if "primary_address" in data:
                data["primary_address"] = upsert_address(
                    data["primary_address"], existing=institution.primary_address
                )
            previous = {field: str(getattr(institution, field) or "") for field in data}
            for field, value in data.items():
                setattr(institution, field, value)
            institution.updated_by = actor
            full_clean_or_raise(institution, "Institution validation failed.")
            institution.save()
            self.invalidate_summary(institution)
            self.audit.record(
                "institution.updated",
                actor=actor,
                obj=institution,
                organization=institution.organization,
                institution=institution,
                previous_state=previous,
                new_state={field: str(value or "") for field, value in data.items()},
                metadata={"fields": sorted(data)},
            )
            return institution

    def _record_status(self, institution, actor, previous, target, reason_code="", reason=""):
        InstitutionStatusHistory.objects.create(
            institution=institution,
            actor=actor,
            previous_status=previous,
            new_status=target,
            reason_code=reason_code[:80],
            reason=reason[:1000],
        )
        self.audit.record(
            f"institution.{target}",
            actor=actor,
            obj=institution,
            organization=institution.organization,
            institution=institution,
            previous_state={"operational_status": previous},
            new_state={"operational_status": target},
            reason_code=reason_code,
            reason=reason,
        )

    def _revoke_institution_assignments(self, institution, reason):
        assignments = UserRoleAssignment.objects.filter(
            scope_type="institution", scope_id=institution.id, status="active"
        )
        service = RoleAssignmentService()
        for assignment in assignments:
            service.revoke_assignment_as_system(
                assignment, reason=reason, system_source="module06.institution_suspension"
            )

    def suspend(self, actor, institution, *, reason_code, reason="", context=None):
        if not self.access.has_permission(actor, "institutions.suspend", context):
            raise OrganizationPermissionDenied("Institution suspension permission is required.")
        with transaction.atomic():
            institution = (
                Institution.objects.select_for_update()
                .select_related("organization")
                .get(pk=institution.pk)
            )
            self.transitions.validate("institution", institution.operational_status, "suspended")
            previous = institution.operational_status
            institution.operational_status = "suspended"
            institution.suspended_at = timezone.now()
            institution.suspended_by = actor
            institution.suspension_reason_code = reason_code[:80]
            institution.public_visibility = "hidden"
            institution.updated_by = actor
            institution.save()
            for membership in institution.memberships.filter(status="active"):
                membership.status = "suspended"
                membership.save(update_fields=("status", "updated_at"))
            self._revoke_institution_assignments(
                institution, f"institution suspension {reason_code}"
            )
            institution.branches.filter(status="active").update(status="suspended")
            self._record_status(institution, actor, previous, "suspended", reason_code, reason)
            self.invalidate_summary(institution)
            return institution

    def restore(self, actor, institution, *, reason="", context=None):
        if not self.access.has_permission(actor, "institutions.restore", context):
            raise OrganizationPermissionDenied("Institution restoration permission is required.")
        with transaction.atomic():
            institution = (
                Institution.objects.select_for_update()
                .select_related("organization")
                .get(pk=institution.pk)
            )
            if institution.operational_status != "suspended":
                raise OrganizationConflictError("Only suspended institutions can be restored.")
            if institution.organization.operational_status != "active":
                raise OrganizationConflictError(
                    "The parent organization must be active before restoring this institution."
                )
            if institution.application_status != "approved":
                raise OrganizationConflictError("Only approved institutions can be restored.")
            previous = institution.operational_status
            institution.operational_status = "active"
            institution.updated_by = actor
            institution.save(update_fields=("operational_status", "updated_by", "updated_at"))
            service = RoleAssignmentService()
            for membership in institution.memberships.filter(status="suspended").select_related(
                "user"
            ):
                membership.status = "active"
                membership.save(update_fields=("status", "updated_at"))
                role = Role.objects.filter(
                    code=INSTITUTION_ROLE_BY_MEMBERSHIP.get(membership.membership_type),
                    is_active=True,
                ).first()
                if role:
                    assignment = service.assign_role_as_system(
                        membership.user,
                        role,
                        scope_type="institution",
                        scope_id=institution.id,
                        reason="institution restored",
                        system_source="module06.institution_restore",
                    )
                    membership.rbac_assignment_reference = assignment.id
                    membership.save(update_fields=("rbac_assignment_reference", "updated_at"))
            institution.branches.filter(status="suspended").update(status="inactive")
            self._record_status(institution, actor, previous, "active", reason=reason)
            self.invalidate_summary(institution)
            return institution
