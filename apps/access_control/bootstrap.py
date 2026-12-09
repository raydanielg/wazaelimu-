from django.db import transaction

from apps.access_control.catalog import BASELINE_PERMISSIONS, SYSTEM_ROLES
from apps.access_control.models import Permission, Role
from apps.access_control.services.permission_service import PermissionService
from apps.access_control.services.role_service import RoleService
from apps.access_control.services.scope_service import ScopeService

SCOPE_DEFINITIONS = [
    {"code": "global", "name": "Global scope", "scope_type": "global"},
    {"code": "self", "name": "Own objects", "scope_type": "self"},
    {"code": "resource", "name": "Individual resource", "scope_type": "resource", "supported_module": "content"},
    {"code": "organization", "name": "Organization", "scope_type": "organization", "supported_module": "organizations"},
    {"code": "legal_entity", "name": "Legal entity", "scope_type": "legal_entity", "supported_module": "organizations"},
    {"code": "institution", "name": "Institution", "scope_type": "institution", "supported_module": "organizations"},
    {"code": "branch", "name": "Branch", "scope_type": "branch", "supported_module": "organizations"},
    {"code": "department", "name": "Department", "scope_type": "department", "supported_module": "institutions"},
    {"code": "assigned_queue", "name": "Assigned review queue", "scope_type": "assigned_queue", "supported_module": "moderation"},
]


def bootstrap_rbac(actor=None):
    permission_service = PermissionService()
    role_service = RoleService()
    scope_service = ScopeService()
    created = {"permissions": 0, "roles": 0, "role_permissions": 0, "scopes": 0}
    with transaction.atomic():
        permissions = []
        for item in BASELINE_PERMISSIONS:
            before = Permission.objects.filter(code=item["code"]).first()
            permission = permission_service.register_permission({**item, "merge_existing": True}, actor)
            if before is None:
                created["permissions"] += 1
            permissions.append(permission)
        for item in SCOPE_DEFINITIONS:
            before = scope_service.register_scope_definition(item, actor)
            created["scopes"] += 0 if before.updated_at != before.created_at else 1
        all_codes = [permission.code for permission in permissions]
        for role_data in SYSTEM_ROLES:
            desired = all_codes if role_data["permissions"] == "__ALL__" else role_data["permissions"]
            role = Role.objects.filter(code=role_data["code"]).first()
            if role is None:
                role = role_service.create_role({
                    "code": role_data["code"], "name": role_data["name"],
                    "description": f"Foundational system role: {role_data['name']}",
                    "is_privileged": role_data.get("privileged", False),
                    "requires_mfa": role_data.get("mfa", False),
                    "requires_recent_authentication": role_data.get("recent", False),
                    "display_order": role_data.get("display_order", 100),
                }, actor=None, system=True)
                created["roles"] += 1
            missing = set(desired) - set(role.role_permissions.values_list("permission__code", flat=True))
            if missing:
                role_service.assign_permissions(role, sorted(missing), actor=None)
                created["role_permissions"] += len(missing)
    from apps.core.models import ModuleRegistry

    ModuleRegistry.objects.filter(code="access-control").update(
        installation_status="installed",
        operational_status="operational",
        is_enabled=True,
        is_critical=True,
        initialization_status="completed",
        api_namespace="/api/v1/access/",
        documentation_reference="docs/modules/module-03-permission-catalog.md",
    )
    return created
