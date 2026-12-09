from django.db import transaction

from apps.access_control.models import Role
from apps.access_control.services.permission_service import PermissionService
from apps.access_control.services.role_service import RoleService

PERMISSIONS = [
    "education_structure.read",
    "education_structure.read_admin",
    "education_categories.create",
    "education_categories.update",
    "education_categories.archive",
    "education_categories.reorder",
    "education_tags.create",
    "education_tags.update",
    "education_tags.archive",
    "education_levels.manage",
    "education_stages.manage",
    "education_grade_levels.manage",
    "education_curricula.create",
    "education_curricula.update",
    "education_curricula.review",
    "education_curricula.approve",
    "education_curricula.activate",
    "education_curricula.archive",
    "education_curricula.remap",
    "education_subjects.manage",
    "education_subjects.map",
    "education_taxonomy.import",
    "education_taxonomy.export",
    "education_taxonomy.import_approve",
]


def bootstrap_education_structure():
    for code in PERMISSIONS:
        PermissionService().register_permission(
            {
                "code": code,
                "name": code.replace(".", " ").replace("_", " "),
                "description": "Module 08 education structure permission",
                "module_code": "education_structure",
                "resource_type": "education_structure",
                "action": "manage"
                if "manage" in code
                or "create" in code
                or "update" in code
                or "activate" in code
                or "import" in code
                else "view",
                "permission_category": "education",
                "is_system": True,
                "is_sensitive": "admin" in code
                or "activate" in code
                or "import" in code
                or "export" in code,
                "requires_mfa": code.endswith("activate"),
                "requires_recent_authentication": code.endswith("activate"),
                "merge_existing": True,
            },
            actor=None,
        )
    for rc in ("administrator", "super_administrator"):
        role = Role.objects.filter(code=rc).first()
        if role:
            with transaction.atomic():
                RoleService().assign_permissions(role, PERMISSIONS, actor=None)
    student = Role.objects.filter(code="student_customer").first()
    if student:
        with transaction.atomic():
            RoleService().assign_permissions(student, ["education_structure.read"], actor=None)
    return {"permissions": len(PERMISSIONS)}
