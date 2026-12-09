from django.core.cache import cache
from django.core.management.base import BaseCommand
from django.db.models import Count
from django.utils import timezone

from apps.access_control.catalog import BASELINE_PERMISSIONS, SYSTEM_ROLES
from apps.access_control.models import (
    Permission,
    Role,
    RoleAssignmentApproval,
    RolePermission,
    ScopeDefinition,
    UserRoleAssignment,
)


class Command(BaseCommand):
    help = "Verify RBAC registry, mappings, assignments, scopes, cache and privileged-role protection."

    def handle(self, *args, **options):
        errors = []
        for model, label in ((Permission, "permission"), (Role, "role")):
            duplicates = model.objects.values("code").annotate(count=Count("id")).filter(count__gt=1)
            if duplicates:
                errors.append(f"duplicate {label} codes")
        permission_codes = set(Permission.objects.values_list("code", flat=True))
        missing_permissions = sorted({item["code"] for item in BASELINE_PERMISSIONS} - permission_codes)
        if missing_permissions:
            errors.append(f"missing baseline permissions: {', '.join(missing_permissions[:5])}")
        for role_data in SYSTEM_ROLES:
            role = Role.objects.filter(code=role_data["code"]).first()
            if role is None:
                errors.append(f"missing system role {role_data['code']}")
                continue
            if not role.is_system or role.role_type != "system":
                errors.append(f"system role protection drift: {role_data['code']}")
            if not role.is_active:
                errors.append(f"inactive system role {role_data['code']}")
        scope_codes = set(ScopeDefinition.objects.filter(is_active=True).values_list("code", flat=True))
        missing_scopes = sorted({"global", "self", "resource", "organization", "institution", "department", "assigned_queue"} - scope_codes)
        if missing_scopes:
            errors.append(f"missing scope definitions: {', '.join(missing_scopes)}")
        now = timezone.now()
        invalid_assignments = UserRoleAssignment.objects.filter(status="active").filter(
            role__is_active=False
        ).count()
        invalid_assignments += UserRoleAssignment.objects.filter(status="active", approval_status__in=("pending", "rejected")).count()
        invalid_assignments += UserRoleAssignment.objects.filter(status="active", valid_until__lte=now).count()
        invalid_assignments += UserRoleAssignment.objects.filter(status="active", user__is_active=False).count()
        if invalid_assignments:
            errors.append("active assignments reference inactive users/roles, invalid approval or expired windows")
        custom_privileged = RolePermission.objects.filter(role__is_system=False, permission__code="access.privileged_roles.assign").count()
        if custom_privileged:
            errors.append("custom role contains protected privileged-role grant")
        orphan_approvals = RoleAssignmentApproval.objects.filter(decision="pending", assignment__status__in=("revoked", "expired", "rejected")).count()
        if orphan_approvals:
            errors.append("pending approvals reference terminal assignments")
        try:
            cache.set("rbac:verify:health", "ok", 10)
            if cache.get("rbac:verify:health") != "ok":
                errors.append("RBAC cache health check failed")
            cache.delete("rbac:verify:health")
        except Exception as exc:
            errors.append(f"RBAC cache unavailable: {exc}")
        if errors:
            for error in errors:
                self.stderr.write(self.style.ERROR(error))
            raise SystemExit(1)
        self.stdout.write(self.style.SUCCESS(
            "RBAC verification passed: "
            f"permissions={Permission.objects.count()} roles={Role.objects.count()} "
            f"mappings={RolePermission.objects.count()} assignments={UserRoleAssignment.objects.count()} "
            f"scopes={ScopeDefinition.objects.count()}"
        ))
