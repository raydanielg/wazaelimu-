from django.core.management.base import BaseCommand, CommandError

from apps.access_control.models import Permission, Role, ScopeDefinition
from apps.core.models import ModuleRegistry
from apps.organizations.constants import MODULE_PERMISSIONS
from apps.organizations.services.hierarchy_service import HierarchyService

REQUIRED_ROLES = (
    "organization_owner",
    "organization_admin",
    "institution_owner",
    "institution_admin",
    "branch_admin",
)
REQUIRED_SCOPES = ("organization", "legal_entity", "institution", "branch")


class Command(BaseCommand):
    help = "Verify Module 06 installation, permissions, scopes, role templates, module registry and hierarchy integrity."

    def handle(self, *args, **options):
        missing_permissions = sorted(
            set(MODULE_PERMISSIONS)
            - set(
                Permission.objects.filter(code__in=MODULE_PERMISSIONS, is_active=True).values_list(
                    "code", flat=True
                )
            )
        )
        missing_roles = [
            code
            for code in REQUIRED_ROLES
            if not Role.objects.filter(code=code, is_active=True).exists()
        ]
        missing_scopes = [
            code
            for code in REQUIRED_SCOPES
            if not ScopeDefinition.objects.filter(scope_type=code, is_active=True).exists()
        ]
        registry = ModuleRegistry.objects.filter(code="organizations").first()
        hierarchy = HierarchyService().integrity_report()
        report = {
            "missing_permissions": missing_permissions,
            "missing_roles": missing_roles,
            "missing_scopes": missing_scopes,
            "module_registered": bool(registry and registry.is_enabled),
            "hierarchy": hierarchy,
        }
        self.stdout.write(str(report))
        if (
            missing_permissions
            or missing_roles
            or missing_scopes
            or not report["module_registered"]
            or not hierarchy["valid"]
        ):
            raise CommandError("Module 06 verification failed.")
        self.stdout.write(self.style.SUCCESS("Module 06 verification passed."))
