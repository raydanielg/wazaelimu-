from django.core.management.base import BaseCommand

from apps.resources.models import Resource


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("--dry-run", action="store_true")

    def handle(self, *a, **k):
        qs = Resource.objects.filter(lifecycle_status="published", visibility_status="public")
        self.stdout.write(
            str(
                {
                    "eligible_public_resources": qs.count(),
                    "dry_run": k.get("dry_run", False),
                    "search_backend": "postgresql_runtime_query",
                }
            )
        )
