from django.core.management.base import BaseCommand

from apps.moderation.models import ModerationCase


class Command(BaseCommand):
    def handle(self, *args, **options):
        rows = {}
        for row in ModerationCase.objects.values("status", "priority"):
            key = f"{row['status']}:{row['priority']}"
            rows[key] = rows.get(key, 0) + 1
        self.stdout.write(str({"cases_by_status_priority": rows, "redacted": True}))
