from django.db import transaction

from apps.access_control.models import Role
from apps.access_control.services.permission_service import PermissionService
from apps.notifications.constants import CATEGORY_DEFAULTS, EVENT_CATALOG
from apps.notifications.models import (
    NotificationCategory,
    NotificationEventDefinition,
    NotificationTemplate,
)
from apps.notifications.services.template_service import TemplateService

PERMISSIONS = [
    "notifications.inbox.view_own",
    "notifications.inbox.manage_own",
    "notifications.devices.view_own",
    "notifications.devices.manage_own",
    "notifications.categories.view",
    "notifications.admin.dashboard.view",
    "notifications.admin.messages.view",
    "notifications.admin.deliveries.view",
    "notifications.admin.deliveries.retry",
    "notifications.admin.templates.view",
    "notifications.admin.templates.create",
    "notifications.admin.templates.update",
    "notifications.admin.templates.publish",
    "notifications.admin.providers.view",
    "notifications.admin.analytics.view",
    "notifications.admin.operations.manage",
]


def bootstrap_notifications():
    for code, (name, module, cls, mandatory) in CATEGORY_DEFAULTS.items():
        NotificationCategory.objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "owning_module": module,
                "classification": cls,
                "is_mandatory": mandatory,
                "allowed_channels": ["in_app", "email", "sms", "push"],
                "default_channels": ["in_app"],
                "requires_marketing_consent": cls == "marketing",
            },
        )
    for event, spec in EVENT_CATALOG.items():
        cat = NotificationCategory.objects.get(code=spec["category"])
        NotificationEventDefinition.objects.update_or_create(
            event_code=event,
            defaults={
                "owning_module": spec["owner"],
                "category": cat,
                "supported_channels": spec["channels"],
                "priority": spec["priority"],
                "required_variables": spec["required"],
                "consent_classification": cat.classification,
                "is_active": True,
            },
        )
        t, _ = NotificationTemplate.objects.get_or_create(
            code=event,
            category=cat,
            defaults={
                "name": event,
                "owning_module": spec["owner"],
                "classification": cat.classification,
                "status": "published",
            },
        )
        if not t.versions.exists():
            for loc in ("en", "sw"):
                for ch in spec["channels"]:
                    body = " ".join("{" + x + "}" for x in spec["required"])
                    v = TemplateService().create_version(
                        t,
                        {
                            "locale": loc,
                            "channel": ch,
                            "title_template": event,
                            "body_text_template": body,
                            "variable_schema": {"required": spec["required"], "optional": []},
                        },
                    )
                    TemplateService().publish(v, None)
    for code in PERMISSIONS:
        PermissionService().register_permission(
            {
                "code": code,
                "name": code.replace(".", " "),
                "description": "Module 07 notification permission",
                "module_code": "notifications",
                "resource_type": "notifications",
                "action": "publish"
                if code.endswith("publish")
                else "manage"
                if ("manage" in code or "retry" in code or "operations" in code)
                else "view",
                "permission_category": "notifications",
                "is_system": True,
                "is_sensitive": "admin" in code,
                "requires_mfa": code.endswith("publish"),
                "requires_recent_authentication": code.endswith("publish"),
                "merge_existing": True,
            },
            actor=None,
        )
    for role_code in ("administrator", "super_administrator"):
        role = Role.objects.filter(code=role_code).first()
        if role:
            from apps.access_control.services.role_service import RoleService

            with transaction.atomic():
                RoleService().assign_permissions(role, PERMISSIONS, actor=None)

    student = Role.objects.filter(code="student_customer").first()
    if student:
        user_permissions = (
            "notifications.inbox.view_own",
            "notifications.inbox.manage_own",
            "notifications.devices.view_own",
            "notifications.devices.manage_own",
            "notifications.categories.view",
        )
        from apps.access_control.services.role_service import RoleService

        with transaction.atomic():
            RoleService().assign_permissions(student, user_permissions, actor=None)
    return {"categories": NotificationCategory.objects.count(), "permissions": len(PERMISSIONS)}
