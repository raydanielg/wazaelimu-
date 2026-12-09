from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.access_control.models import Permission
from apps.notifications.bootstrap import PERMISSIONS
from apps.notifications.constants import EVENT_CATALOG
from apps.notifications.models import (
    NotificationCategory,
    NotificationEventDefinition,
    NotificationTemplate,
    NotificationTemplateVersion,
)


class Command(BaseCommand):
    def handle(self, *a, **k):
        missing_permissions = [
            x for x in PERMISSIONS if not Permission.objects.filter(code=x, is_active=True).exists()
        ]
        missing_events = [
            x
            for x in EVENT_CATALOG
            if not NotificationEventDefinition.objects.filter(event_code=x, is_active=True).exists()
        ]
        missing_templates = []
        for event, spec in EVENT_CATALOG.items():
            for locale in ("en", "sw"):
                for channel in spec["channels"]:
                    exists = NotificationTemplateVersion.objects.filter(
                        template__code=event,
                        locale=locale,
                        channel=channel,
                        status="published",
                    ).exists()
                    if not exists:
                        missing_templates.append(f"{event}:{locale}:{channel}")
        production_gaps = []
        if getattr(settings, "ENVIRONMENT", "development") == "production":
            if not getattr(settings, "NOTIFICATION_INTERNAL_SERVICE_TOKEN", ""):
                production_gaps.append("missing_internal_service_token")
            providers = getattr(settings, "NOTIFICATION_PROVIDERS", {})
            if providers.get("push") == "fcm":
                production_gaps.append("fcm_not_certified_in_this_codebase")
        report = {
            "categories": NotificationCategory.objects.count(),
            "events": NotificationEventDefinition.objects.filter(is_active=True).count(),
            "templates": NotificationTemplate.objects.count(),
            "published_versions": NotificationTemplateVersion.objects.filter(
                status="published"
            ).count(),
            "missing_permissions": missing_permissions,
            "missing_events": missing_events,
            "missing_template_versions": len(missing_templates),
            "missing_template_version_examples": missing_templates[:10],
            "production_gaps": production_gaps,
        }
        self.stdout.write(str(report))
        if missing_permissions or missing_events or missing_templates or not report["categories"]:
            raise CommandError("Notification verification failed.")
        self.stdout.write(self.style.SUCCESS("Notification verification passed."))
