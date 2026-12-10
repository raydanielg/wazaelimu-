from django.core.management.base import BaseCommand

from apps.discovery_search.models import ResourceSearchDocument
from apps.discovery_search.services.indexing import SearchIndexService


class Command(BaseCommand):
    help = "Inspect or reconcile missing/stale search projection documents."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--limit", type=int, default=None)

    def handle(self, *args, **options):
        limit = options["limit"]
        if limit is not None:
            limit = max(1, min(limit, 100000))
        service = SearchIndexService()
        report = service.reconcile(limit=limit)
        self.stdout.write(f"Missing: {len(report['missing'])}; stale: {len(report['stale'])}.")
        if options["apply"]:
            for resource_id in report["missing"]:
                service.index_resource(resource_id)
            for resource_id in report["stale"]:
                ResourceSearchDocument.objects.filter(resource_id=resource_id).delete()
            self.stdout.write("Applied projection reconciliation.")
        else:
            self.stdout.write("Dry run: no projection documents changed.")
