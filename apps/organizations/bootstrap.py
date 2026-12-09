from django.db import transaction

from apps.access_control.models import Role
from apps.access_control.services.permission_service import PermissionService
from apps.access_control.services.role_service import RoleService
from apps.access_control.services.scope_service import ScopeService
from apps.core.models import ModuleRegistry, PlatformPolicy
from apps.core.services.module_registry_service import ModuleRegistryService
from apps.core.services.policy_service import PolicyService
from apps.organizations.constants import MODULE_PERMISSIONS

ACTION_MAP = {
    "view_own": "view",
    "view_public": "view",
    "view": "view",
    "create": "create",
    "update_own": "update",
    "update": "update",
    "manage_members": "manage",
    "manage_legal_entities": "manage",
    "manage_institutions": "manage",
    "manage_relationships": "manage",
    "manage_branches": "manage",
    "manage_ownership": "manage",
    "manage_verification": "manage",
    "manage_address": "manage",
    "manage": "manage",
    "review": "view",
    "approve": "approve",
    "reject": "reject",
    "suspend": "suspend",
    "restore": "restore",
    "activate": "restore",
    "deactivate": "suspend",
    "verify": "approve",
    "view_sensitive_data": "view",
    "view_history": "audit",
    "invite": "create",
    "revoke": "revoke",
    "link": "create",
    "unlink": "delete",
    "affiliate": "create",
    "revoke_affiliation": "revoke",
    "list": "list",
}
SENSITIVE_ACTIONS = {
    "approve",
    "reject",
    "suspend",
    "restore",
    "revoke",
    "delete",
    "manage",
    "audit",
}


def permission_payload(code):
    parts = code.split(".")
    action_key = ".".join(parts[2:]) if len(parts) > 2 else parts[-1]
    action = ACTION_MAP.get(action_key, ACTION_MAP.get(parts[-1], "manage"))
    resource = parts[1] if len(parts) > 2 else parts[0]
    sensitive = action in SENSITIVE_ACTIONS or code.endswith("view_sensitive_data")
    return {
        "code": code,
        "name": code.replace(".", " ").replace("_", " ").title(),
        "description": f"Module 06 organization/institution permission: {code}",
        "module_code": parts[0],
        "resource_type": resource,
        "action": action,
        "permission_category": "organization_institution_management",
        "is_system": True,
        "is_sensitive": sensitive,
        "requires_mfa": action in {"approve", "reject", "suspend", "restore"}
        or code.endswith("manage_ownership"),
        "requires_recent_authentication": action in {"approve", "reject", "suspend", "restore"}
        or code.endswith("manage_ownership"),
        "merge_existing": True,
    }


def ensure_role(role_service, code, name, description, display_order=90):
    role = Role.objects.filter(code=code).first()
    if role:
        return role, False
    return role_service.create_role(
        {
            "code": code,
            "name": name,
            "description": description,
            "is_privileged": False,
            "is_assignable": True,
            "is_active": True,
            "display_order": display_order,
        },
        actor=None,
        system=False,
    ), True


def grant(role_service, role, codes):
    before = role.role_permissions.count()
    role_service.assign_permissions(role, list(codes), actor=None)
    return max(role.role_permissions.count() - before, 0)


ORGANIZATION_SCOPED_TEMPLATES = {
    "organization_owner": (
        "Organization owner",
        (
            "organizations.view_own",
            "organizations.update_own",
            "organizations.manage_members",
            "organizations.manage_legal_entities",
            "organizations.manage_institutions",
            "organizations.manage_relationships",
            "organizations.manage_branches",
            "organizations.manage_ownership",
            "organizations.members.view",
            "organizations.members.invite",
            "organizations.members.manage",
            "organizations.members.revoke",
            "legal_entities.view",
            "legal_entities.create",
            "legal_entities.update",
            "organizations.publishers.view",
            "organizations.publishers.link",
            "organizations.publishers.unlink",
            "organizations.creators.view",
            "organizations.creators.affiliate",
            "organizations.creators.revoke_affiliation",
        ),
    ),
    "organization_admin": (
        "Organization administrator",
        (
            "organizations.view_own",
            "organizations.update_own",
            "organizations.manage_members",
            "organizations.manage_legal_entities",
            "organizations.manage_institutions",
            "organizations.manage_relationships",
            "organizations.manage_branches",
            "organizations.members.view",
            "organizations.members.invite",
            "organizations.members.manage",
            "organizations.members.revoke",
            "legal_entities.view",
            "legal_entities.create",
            "legal_entities.update",
            "organizations.publishers.view",
            "organizations.publishers.link",
            "organizations.creators.view",
            "organizations.creators.affiliate",
        ),
    ),
    "organization_manager": (
        "Organization manager",
        (
            "organizations.view_own",
            "organizations.update_own",
            "organizations.manage_institutions",
            "organizations.manage_branches",
            "organizations.members.view",
            "legal_entities.view",
            "organizations.publishers.view",
            "organizations.creators.view",
        ),
    ),
    "organization_representative": (
        "Organization authorized representative",
        ("organizations.view_own", "organizations.members.view", "legal_entities.view"),
    ),
    "organization_staff": (
        "Organization staff",
        ("organizations.view_own", "organizations.members.view"),
    ),
    "organization_contributor": ("Organization contributor", ("organizations.view_own",)),
    "organization_observer": ("Organization observer", ("organizations.view_own",)),
    "institution_owner": (
        "Institution owner",
        (
            "institutions.view_own",
            "institutions.update_own",
            "institutions.manage_members",
            "institutions.manage_branches",
            "institutions.manage_verification",
            "institutions.view_history",
            "institutions.members.view",
            "institutions.members.invite",
            "institutions.members.manage",
            "institutions.members.revoke",
            "branches.view",
            "branches.create",
            "branches.update",
            "branches.activate",
            "branches.deactivate",
            "branches.manage_address",
        ),
    ),
    "institution_admin": (
        "Institution administrator",
        (
            "institutions.view_own",
            "institutions.update_own",
            "institutions.manage_members",
            "institutions.manage_branches",
            "institutions.manage_verification",
            "institutions.view_history",
            "institutions.members.view",
            "institutions.members.invite",
            "institutions.members.manage",
            "institutions.members.revoke",
            "branches.view",
            "branches.create",
            "branches.update",
            "branches.activate",
            "branches.deactivate",
            "branches.manage_address",
        ),
    ),
    "institution_head": (
        "Institution head",
        (
            "institutions.view_own",
            "institutions.update_own",
            "institutions.manage_members",
            "institutions.manage_branches",
            "institutions.view_history",
            "institutions.members.view",
            "institutions.members.invite",
            "branches.view",
            "branches.create",
            "branches.update",
        ),
    ),
    "institution_academic_administrator": (
        "Institution academic administrator",
        (
            "institutions.view_own",
            "institutions.view_history",
            "institutions.members.view",
            "branches.view",
        ),
    ),
    "institution_educator": ("Institution educator", ("institutions.view_own", "branches.view")),
    "institution_support_staff": (
        "Institution support staff",
        ("institutions.view_own", "branches.view"),
    ),
    "institution_administrative_staff": (
        "Institution administrative staff",
        ("institutions.view_own", "institutions.members.view", "branches.view"),
    ),
    "institution_representative": (
        "Institution representative",
        ("institutions.view_own", "institutions.members.view"),
    ),
    "institution_observer": ("Institution observer", ("institutions.view_own",)),
    "branch_admin": (
        "Branch administrator",
        (
            "branches.view",
            "branches.update",
            "branches.activate",
            "branches.deactivate",
            "branches.manage_address",
        ),
    ),
}


def bootstrap_organizations():
    permission_service = PermissionService()
    role_service = RoleService()
    scope_service = ScopeService()
    result = {
        "permissions_created": 0,
        "roles_created": 0,
        "role_permissions_created": 0,
        "scopes_created": 0,
        "policies_created": 0,
    }
    with transaction.atomic():
        for code in MODULE_PERMISSIONS:
            payload = permission_payload(code)
            before = permission_service.register_permission(payload, actor=None)
            result["permissions_created"] += int(before.created_at == before.updated_at)

        for item in (
            {
                "code": "organization",
                "name": "Organization",
                "scope_type": "organization",
                "supported_module": "organizations",
            },
            {
                "code": "legal_entity",
                "name": "Legal entity",
                "scope_type": "legal_entity",
                "supported_module": "organizations",
            },
            {
                "code": "institution",
                "name": "Institution",
                "scope_type": "institution",
                "supported_module": "organizations",
            },
            {
                "code": "branch",
                "name": "Branch",
                "scope_type": "branch",
                "supported_module": "organizations",
            },
        ):
            existing = scope_service.register_scope_definition(item, actor=None)
            result["scopes_created"] += int(existing.created_at == existing.updated_at)

        for code, (name, permissions) in ORGANIZATION_SCOPED_TEMPLATES.items():
            role, created = ensure_role(
                role_service, code, name, f"Module 06 scoped role template: {name}"
            )
            result["roles_created"] += int(created)
            result["role_permissions_created"] += grant(role_service, role, permissions)

        # Verified baseline users may start controlled onboarding applications. They do not
        # receive review, approval, administration or cross-tenant access.
        student = Role.objects.filter(code="student_customer").first()
        if student:
            result["role_permissions_created"] += grant(
                role_service, student, ("organizations.create", "institutions.create")
            )

        # Platform-level administrator templates need review/admin operations. Membership
        # role templates remain unassigned until a controlled membership workflow runs.
        for admin_code in ("administrator", "super_administrator"):
            admin = Role.objects.filter(code=admin_code).first()
            if admin:
                result["role_permissions_created"] += grant(role_service, admin, MODULE_PERMISSIONS)

    policies = (
        (
            "organizations.onboarding",
            "Organization onboarding policy",
            {
                "enabled": True,
                "requires_approval": True,
                "require_active_account": True,
                "require_verified_contact": True,
                "verification_required": True,
                "invitation_expiry_hours": 72,
                "minimum_active_owners": 1,
            },
        ),
        (
            "institutions.onboarding",
            "Institution onboarding policy",
            {
                "enabled": True,
                "requires_approval": True,
                "require_active_account": True,
                "require_verified_contact": True,
                "verification_required": True,
                "invitation_expiry_hours": 72,
                "minimum_active_owners": 1,
            },
        ),
    )
    service = PolicyService()
    for key, name, configuration in policies:
        if PlatformPolicy.objects.filter(key=key).exists():
            continue
        service.create_or_update_policy(
            {
                "key": key,
                "name": name,
                "description": "Module 06 configurable onboarding policy. Values require product-owner review.",
                "policy_type": "business_onboarding",
                "configuration": configuration,
            },
            actor=None,
            reason="module 06 bootstrap",
        )
        result["policies_created"] += 1

    ModuleRegistryService().register_module(
        {
            "code": "organizations",
            "name": "Organization & Institution Management",
            "description": "Organization, legal entity, institution, branch, membership and verification management.",
            "version": "1.0.0",
            "group": "education",
            "app_label": "apps.organizations",
            "installation_status": "installed",
            "operational_status": "operational",
            "is_enabled": True,
            "is_critical": True,
            "initialization_status": "initialized",
            "display_order": 6,
            "api_namespace": "/api/v1/organizations/",
            "documentation_reference": "docs/architecture/module-06-organization-architecture.md",
            "dependencies": ["core", "identity", "access-control"],
        },
        actor=None,
    )
    ModuleRegistry.objects.filter(code="organizations").update(
        installation_status="installed",
        operational_status="operational",
        is_enabled=True,
        initialization_status="initialized",
    )
    return result
