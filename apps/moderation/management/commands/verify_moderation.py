from django.core.management.base import BaseCommand, CommandError

from apps.access_control.models import Permission
from apps.moderation.bootstrap import PERMISSIONS
from apps.moderation.models import ModerationCase, ModerationDecision, ReviewChecklist


class Command(BaseCommand):
    def handle(self, *args, **options):
        missing_permissions = [
            p for p in PERMISSIONS if not Permission.objects.filter(code=p, is_active=True).exists()
        ]
        invalid_cases = ModerationCase.objects.filter(checklist__isnull=True).count()
        incomplete_approved = ModerationCase.objects.filter(
            status="approved", decisions__isnull=True
        ).count()
        unsynced = ModerationDecision.objects.exclude(resource_sync_status="synchronized").count()
        report = {
            "missing_permissions": missing_permissions,
            "cases_missing_checklist": invalid_cases,
            "approved_cases_missing_decisions": incomplete_approved,
            "unsynchronized_decisions": unsynced,
            "active_checklists": ReviewChecklist.objects.filter(status="active").count(),
        }
        self.stdout.write(str(report))
        if missing_permissions or invalid_cases or incomplete_approved:
            raise CommandError("moderation verification failed")
        self.stdout.write(self.style.SUCCESS("Moderation verification passed."))
