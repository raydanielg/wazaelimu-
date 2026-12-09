from django.db import transaction

from apps.access_control.models import Role
from apps.access_control.services.permission_service import PermissionService
from apps.access_control.services.role_service import RoleService
from apps.resources.models import ResourceTypeDefinition

PERMISSIONS = [
    "resources.catalogue.read",
    "resources.public_detail.read",
    "resources.private_detail.read",
    "resources.create",
    "resources.read_own",
    "resources.update_own",
    "resources.save_draft",
    "resources.validate_own",
    "resources.submit_own",
    "resources.create_version_own",
    "resources.archive_own",
    "resources.read_admin",
    "resources.manage_admin",
    "resources.archive_admin",
    "resources.suspend_admin",
    "resources.restore_admin",
    "resources.manage_types",
    "resources.inspect_history",
]


def bootstrap_resources():
    for code in PERMISSIONS:
        PermissionService().register_permission(
            {
                "code": code,
                "name": code.replace(".", " ").replace("_", " "),
                "description": "Module 09 resource permission",
                "module_code": "resources",
                "resource_type": "resources",
                "action": "manage"
                if any(
                    x in code
                    for x in (
                        "create",
                        "update",
                        "submit",
                        "archive",
                        "suspend",
                        "restore",
                        "manage",
                    )
                )
                else "view",
                "permission_category": "resources",
                "is_system": True,
                "is_sensitive": "admin" in code or "suspend" in code,
                "requires_mfa": False,
                "requires_recent_authentication": False,
                "merge_existing": True,
            },
            actor=None,
        )
    for rc in ("administrator", "super_administrator"):
        role = Role.objects.filter(code=rc).first()
        if role:
            with transaction.atomic():
                RoleService().assign_permissions(role, PERMISSIONS, actor=None)
    for rc, perms in (
        (
            "creator",
            [
                "resources.catalogue.read",
                "resources.public_detail.read",
                "resources.create",
                "resources.read_own",
                "resources.update_own",
                "resources.save_draft",
                "resources.validate_own",
                "resources.submit_own",
                "resources.create_version_own",
                "resources.archive_own",
            ],
        ),
        ("student_customer", ["resources.catalogue.read", "resources.public_detail.read"]),
    ):
        role = Role.objects.filter(code=rc).first()
        if role:
            with transaction.atomic():
                RoleService().assign_permissions(role, perms, actor=None)
    defaults = (
        ("series", "Series", True),
        ("video", "Video", False),
        ("practical", "Practical", False),
        ("ebook", "Ebook", False),
        ("book", "Book", False),
        ("notes", "Notes", False),
        ("past_paper", "Past Paper", False),
        ("tutorial", "Tutorial", False),
    )
    for i, (c, n, series) in enumerate(defaults):
        ResourceTypeDefinition.objects.get_or_create(
            code=c, defaults={"name": n, "display_order": i, "supports_series_structure": series}
        )
    return {"permissions": len(PERMISSIONS), "types": ResourceTypeDefinition.objects.count()}
