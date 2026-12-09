from django.db import transaction

from apps.access_control.models import Permission, Role, RolePermission, ScopeDefinition
from apps.core.services.policy_service import PolicyService
from apps.creators.constants import MODULE_PERMISSIONS

ACTION_MAP = {
    "create": "create", "update": "update", "update_draft": "update", "submit": "publish",
    "withdraw": "cancel", "view_own": "view", "view": "view", "evidence.submit": "create",
    "review": "view", "approve": "approve", "reject": "reject", "suspend": "suspend",
    "restore": "restore", "invite": "create", "manage": "manage", "revoke": "revoke",
    "transfer": "manage", "view_public": "view",
}


def permission_payload(code):
    parts = code.split(".")
    module = parts[0]
    resource = parts[1]
    action_key = ".".join(parts[2:])
    action = ACTION_MAP.get(action_key, ACTION_MAP.get(parts[-1], "manage"))
    sensitive = action in {"approve", "reject", "suspend", "restore", "revoke", "manage"} or "verification.review" in code
    return {
        "code": code,
        "name": code.replace(".", " ").replace("_", " ").title(),
        "description": f"Module 05 permission: {code}",
        "module_code": module,
        "resource_type": resource,
        "action": action,
        "permission_category": "creator_publisher_management",
        "is_system": True,
        "is_sensitive": sensitive,
        "requires_mfa": action in {"approve", "reject", "suspend", "restore"} or code.endswith("ownership.transfer"),
        "requires_recent_authentication": action in {"approve", "reject", "suspend", "restore"} or code.endswith("ownership.transfer"),
    }


def grant(role, codes):
    count = 0
    for permission in Permission.objects.filter(code__in=codes):
        _, created = RolePermission.objects.get_or_create(role=role, permission=permission)
        count += int(created)
    return count


def ensure_role(code, name, description):
    role, created = Role.objects.get_or_create(
        code=code,
        defaults={
            "name": name, "description": description, "role_type": "custom", "is_system": False,
            "is_privileged": False, "is_assignable": True, "is_active": True, "display_order": 80,
        },
    )
    return role, created


def bootstrap_creator_management():
    result = {"permissions_created": 0, "roles_created": 0, "role_permissions_created": 0, "policies_created": 0, "scopes_created": 0}
    with transaction.atomic():
        for code in MODULE_PERMISSIONS:
            payload = permission_payload(code)
            _, created = Permission.objects.update_or_create(code=code, defaults={k: v for k, v in payload.items() if k != "code"})
            result["permissions_created"] += int(created)

        scope, created = ScopeDefinition.objects.update_or_create(
            code="publisher", defaults={"name": "Publisher business scope", "scope_type": "publisher", "supported_module": "creators", "is_active": True}
        )
        result["scopes_created"] += int(created)

        student = Role.objects.filter(code="student_customer").first()
        creator = Role.objects.filter(code="creator").first()
        reviewer = Role.objects.filter(code="reviewer_moderator").first()
        admin = Role.objects.filter(code="administrator").first()
        superadmin = Role.objects.filter(code="super_administrator").first()
        if student:
            result["role_permissions_created"] += grant(student, (
                "creators.application.create", "creators.application.update_draft", "creators.application.submit",
                "creators.application.withdraw", "creators.application.view_own", "creators.verification.submit",
                "creators.verification.view_own", "creators.verification.evidence.submit",
                "publishers.profile.create", "publishers.application.submit", "publishers.application.view_own",
                "publishers.verification.submit",
            ))
        if creator:
            result["role_permissions_created"] += grant(creator, (
                "creators.profile.view_own", "creators.profile.update_own", "creators.profile.view_public",
                "creators.application.view_own", "creators.verification.view_own",
            ))
        if reviewer:
            result["role_permissions_created"] += grant(reviewer, (
                "creators.verification.review", "creators.verification.approve", "creators.verification.reject",
                "publishers.verification.review", "publishers.verification.approve", "publishers.verification.reject",
            ))
        if admin:
            result["role_permissions_created"] += grant(admin, MODULE_PERMISSIONS)
        if superadmin:
            result["role_permissions_created"] += grant(superadmin, MODULE_PERMISSIONS)

        owner, c = ensure_role("publisher_owner", "Publisher owner", "Scoped owner of an approved publisher business.")
        result["roles_created"] += int(c)
        manager, c = ensure_role("publisher_manager", "Publisher manager", "Scoped manager of an approved publisher business.")
        result["roles_created"] += int(c)
        contributor, c = ensure_role("publisher_contributor", "Publisher contributor", "Scoped contributor for an approved publisher business.")
        result["roles_created"] += int(c)
        result["role_permissions_created"] += grant(owner, (
            "publishers.profile.view_own", "publishers.profile.update_own", "publishers.members.view",
            "publishers.members.invite", "publishers.members.manage", "publishers.members.revoke", "publishers.ownership.transfer",
        ))
        result["role_permissions_created"] += grant(manager, (
            "publishers.profile.view_own", "publishers.profile.update_own", "publishers.members.view",
            "publishers.members.invite", "publishers.members.manage", "publishers.members.revoke",
        ))
        result["role_permissions_created"] += grant(contributor, ("publishers.profile.view_own", "publishers.members.view"))

    service = PolicyService()
    policies = (
        ("creators.eligibility", "Creator eligibility", {"enabled": True, "requires_approval": True, "require_active_account": True, "require_verified_contact": True, "allowed_creator_types": ["teacher", "author", "independent_creator", "educational_content_creator", "tutor", "subject_specialist", "other_configured_type"]}),
        ("creators.verification_requirements", "Creator verification requirements", {"verification_required": True, "required_evidence_types": []}),
        ("publishers.eligibility", "Publisher eligibility", {"enabled": True, "requires_approval": True, "require_active_account": True, "require_verified_contact": True}),
        ("publishers.verification_requirements", "Publisher verification requirements", {"verification_required": True, "required_evidence_types": []}),
        ("publishers.membership", "Publisher membership policy", {"allow_multiple_publishers_per_user": True, "minimum_active_owners": 1, "invitation_expiry_hours": 72}),
    )
    for key, name, configuration in policies:
        try:
            service.get_policy(key)
            exists = True
        except Exception:
            exists = False
        if not exists:
            service.create_or_update_policy({"key": key, "name": name, "description": "Module 05 configurable product policy. Values require product-owner review.", "policy_type": "business_onboarding", "configuration": configuration}, actor=None, reason="module 05 bootstrap")
            result["policies_created"] += 1
    return result
