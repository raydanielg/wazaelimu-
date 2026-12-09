from apps.access_control.models import Permission, Role, RolePermission
from apps.users.constants import PROFILE_PERMISSIONS


def bootstrap_user_profiles():
    created = 0
    for code in PROFILE_PERMISSIONS:
        parts = code.split(".")
        resource = parts[1]
        action = parts[-1]
        action_map = {
            "view_own": "view",
            "update_own": "update",
            "view_public": "view",
            "manage_public_visibility": "manage",
            "manage_customer_profile": "manage",
            "manage_preferences": "manage",
            "manage_notification_preferences": "manage",
            "manage_privacy": "manage",
            "manage_avatar": "manage",
            "view_profiles": "view",
            "update_profiles": "update",
            "view_profile_history": "audit",
            "manage_profile_restrictions": "manage",
        }
        obj, was = Permission.objects.get_or_create(
            code=code,
            defaults={
                "name": code.replace(".", " ").replace("_", " "),
                "module_code": "users",
                "resource_type": resource,
                "action": action_map.get(code, action),
                "permission_category": "profile",
                "is_system": True,
            },
        )
        created += was
    student = Role.objects.filter(code="student_customer").first()
    superadmin = Role.objects.filter(code="super_administrator").first()
    if student:
        for code in PROFILE_PERMISSIONS[:9]:
            p = Permission.objects.get(code=code)
            RolePermission.objects.get_or_create(role=student, permission=p)
    if superadmin:
        for p in Permission.objects.filter(code__in=PROFILE_PERMISSIONS):
            RolePermission.objects.get_or_create(role=superadmin, permission=p)
    return {"permissions_created": created}
