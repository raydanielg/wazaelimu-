from django.core.management.base import BaseCommand, CommandError

from apps.access_control.models import Permission
from apps.resources.bootstrap import PERMISSIONS
from apps.resources.models import Resource


class Command(BaseCommand):
    def handle(self, *a, **k):
        missing = [
            x for x in PERMISSIONS if not Permission.objects.filter(code=x, is_active=True).exists()
        ]
        invalid = Resource.objects.filter(
            lifecycle_status="published", current_published_version__isnull=True
        ).count()
        report = {
            "missing_permissions": missing,
            "published_without_version": invalid,
            "resources": Resource.objects.count(),
        }
        self.stdout.write(str(report))
        if missing or invalid:
            raise CommandError("resource verification failed")
        self.stdout.write(self.style.SUCCESS("Resource verification passed."))
