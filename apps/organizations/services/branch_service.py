from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction

from apps.organizations.adapters.access_control.module_03_adapter import (
    Module03AccessControlAdapter,
)
from apps.organizations.exceptions import (
    OrganizationConflictError,
    OrganizationPermissionDenied,
    OrganizationValidationError,
)
from apps.organizations.models import Branch, BranchHistory
from apps.organizations.services.address_utils import upsert_address
from apps.organizations.services.organization_audit_service import OrganizationAuditService

EDITABLE = {
    "name",
    "branch_type",
    "description",
    "address",
    "contact_reference",
    "timezone_override",
    "operational_start_date",
    "operational_end_date",
}


class BranchService:
    def __init__(self):
        self.access = Module03AccessControlAdapter()
        self.audit = OrganizationAuditService()

    def can_manage_institution_branches(self, actor, institution, context=None):
        return self.access.has_scoped_permission(
            actor, "institutions.manage_branches", "institution", institution.id, context
        ) or self.access.has_scoped_permission(
            actor,
            "organizations.manage_branches",
            "organization",
            institution.organization_id,
            context,
        )

    def can_manage_branch(self, actor, branch, permission="branches.update", context=None):
        return self.access.has_scoped_permission(
            actor, permission, "branch", branch.id, context
        ) or self.can_manage_institution_branches(actor, branch.institution, context)

    def assert_parent_active(self, institution):
        if (
            institution.operational_status != "active"
            or institution.organization.operational_status != "active"
        ):
            raise OrganizationConflictError("The parent institution or organization is not active.")

    def history(self, branch, actor, action, previous, new, reason=""):
        BranchHistory.objects.create(
            branch=branch,
            actor=actor,
            action=action,
            previous_values=previous,
            new_values=new,
            reason=reason[:1000],
        )
        self.audit.record(
            f"branch.{action}",
            actor=actor,
            obj=branch,
            organization=branch.institution.organization,
            institution=branch.institution,
            branch=branch,
            previous_state=previous,
            new_state=new,
            reason=reason,
        )

    def create(self, actor, institution, data, *, context=None):
        if not self.can_manage_institution_branches(actor, institution, context):
            raise OrganizationPermissionDenied("Branch creation permission is required.")
        self.assert_parent_active(institution)
        if Branch.objects.filter(
            institution=institution, branch_code=data.get("branch_code", "")
        ).exists():
            raise OrganizationConflictError(
                "A matching branch code already exists for this institution."
            )
        try:
            with transaction.atomic():
                address = upsert_address(data.get("address"))
                branch = Branch(
                    institution=institution,
                    branch_code=data.get("branch_code", ""),
                    name=data.get("name", ""),
                    branch_type=data.get("branch_type", "campus"),
                    description=data.get("description", ""),
                    address=address,
                    contact_reference=data.get("contact_reference"),
                    timezone_override=data.get("timezone_override", ""),
                    status="active" if data.get("activate", True) else "draft",
                    is_primary=bool(data.get("is_primary", False)),
                    operational_start_date=data.get("operational_start_date"),
                    operational_end_date=data.get("operational_end_date"),
                    created_by=actor,
                    updated_by=actor,
                )
                if branch.is_primary:
                    Branch.objects.filter(institution=institution, is_primary=True).update(
                        is_primary=False
                    )
                branch.full_clean()
                branch.save()
                self.history(
                    branch,
                    actor,
                    "created",
                    {},
                    {"name": branch.name, "status": branch.status, "is_primary": branch.is_primary},
                )
                return branch
        except IntegrityError as exc:
            raise OrganizationConflictError(
                "A matching branch code or active primary branch already exists."
            ) from exc
        except DjangoValidationError as exc:
            raise OrganizationValidationError(
                "Branch validation failed.",
                details=getattr(exc, "message_dict", {"errors": exc.messages}),
            ) from exc

    def update(self, actor, branch, data, *, context=None):
        if not self.can_manage_branch(actor, branch, "branches.update", context):
            raise OrganizationPermissionDenied("Branch update permission is required.")
        forbidden = set(data) - EDITABLE
        if forbidden:
            raise OrganizationValidationError(
                "Unsupported branch fields.", details={"fields": sorted(forbidden)}
            )
        with transaction.atomic():
            branch = (
                Branch.objects.select_for_update()
                .select_related("institution", "institution__organization")
                .get(pk=branch.pk)
            )
            data = dict(data)
            if "address" in data:
                data["address"] = upsert_address(data["address"], existing=branch.address)
            if branch.status in {"closed"}:
                raise OrganizationConflictError("Closed branches cannot be edited.")
            previous = {f: str(getattr(branch, f) or "") for f in data}
            for f, v in data.items():
                setattr(branch, f, v)
            branch.updated_by = actor
            branch.full_clean()
            branch.save()
            self.history(
                branch, actor, "updated", previous, {f: str(v or "") for f, v in data.items()}
            )
            return branch

    def transition(self, actor, branch, target, *, context=None):
        permission = {
            "active": "branches.activate",
            "inactive": "branches.deactivate",
            "suspended": "branches.deactivate",
        }.get(target, "branches.update")
        if not self.can_manage_branch(actor, branch, permission, context):
            raise OrganizationPermissionDenied("Branch status permission is required.")
        with transaction.atomic():
            branch = (
                Branch.objects.select_for_update()
                .select_related("institution", "institution__organization")
                .get(pk=branch.pk)
            )
            if target == "active":
                self.assert_parent_active(branch.institution)
            if branch.status == target:
                return branch
            if branch.status == "closed":
                raise OrganizationConflictError("Closed branches cannot transition.")
            previous = branch.status
            branch.status = target
            branch.updated_by = actor
            branch.full_clean()
            branch.save(update_fields=("status", "updated_by", "updated_at"))
            self.history(branch, actor, target, {"status": previous}, {"status": target})
            return branch

    def set_primary(self, actor, branch, *, context=None):
        if not self.can_manage_branch(actor, branch, "branches.update", context):
            raise OrganizationPermissionDenied("Primary branch permission is required.")
        with transaction.atomic():
            branch = (
                Branch.objects.select_for_update().select_related("institution").get(pk=branch.pk)
            )
            if branch.status not in {"active", "draft"}:
                raise OrganizationConflictError("Only active or draft branches can become primary.")
            Branch.objects.filter(institution=branch.institution, is_primary=True).exclude(
                pk=branch.pk
            ).update(is_primary=False)
            old = branch.is_primary
            branch.is_primary = True
            branch.save(update_fields=("is_primary", "updated_at"))
            self.history(branch, actor, "set_primary", {"is_primary": old}, {"is_primary": True})
            return branch
