from django.core.management.base import BaseCommand

from apps.resources.models import Resource


class Command(BaseCommand):
    def handle(self, *a, **k):
        report = {
            "published_without_approved_version": Resource.objects.filter(
                lifecycle_status="published"
            )
            .exclude(current_published_version__version_status="published")
            .count(),
            "draft_without_draft_version": Resource.objects.filter(
                lifecycle_status="draft", current_draft_version__isnull=True
            ).count(),
            "archived_but_public": Resource.objects.filter(
                lifecycle_status="archived", visibility_status="public"
            ).count(),
        }
        self.stdout.write(str(report))
