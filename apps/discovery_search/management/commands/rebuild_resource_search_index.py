from django.core.management.base import BaseCommand

from apps.discovery_search.services.indexing import SearchIndexService
from apps.resources.models import Resource


class Command(BaseCommand):
    help = "Rebuild the derived public resource search projection; dry-run by default."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--limit", type=int, default=None)

    def handle(self, *args, **options):
        limit = options["limit"]
        if limit is not None:
            limit = max(1, min(limit, 100000))
        if not options["apply"]:
            count = Resource.objects.filter(
                lifecycle_status="published", visibility_status="public"
            ).count()
            self.stdout.write(f"Dry run: {count} public resources would be checked.")
            return
        result = SearchIndexService().rebuild(limit=limit)
        self.stdout.write(f"Checked {result['checked']} resources; indexed {result['indexed']}.")
