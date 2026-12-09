from django.core.management.base import BaseCommand

from apps.moderation.models import ModerationCase


class Command(BaseCommand):
    def handle(self, *args, **options):
        counts = {}
        for row in ModerationCase.objects.values("status"):
            counts[row["status"]] = counts.get(row["status"], 0) + 1
        self.stdout.write(str({"queue_projection": counts, "authoritative_source": "database"}))
