from django.core.management.base import BaseCommand, CommandError

from apps.ratings_reviews.models import ResourceReview
from apps.ratings_reviews.services.aggregation import RatingAggregationService


class Command(BaseCommand):
    help = "Rebuild rating summaries. Defaults to a dry run; pass --apply to write projections."

    def add_arguments(self, parser):
        parser.add_argument("--resource-id")
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        resources = ResourceReview.objects.values_list("resource_id", flat=True).distinct()
        if options["resource_id"]:
            resources = resources.filter(resource_id=options["resource_id"])
            if not resources.exists():
                raise CommandError("No reviews exist for the requested resource.")
        ids = list(resources)
        self.stdout.write(f"Resources to rebuild: {len(ids)}")
        if not options["apply"]:
            self.stdout.write("Dry run: no summaries changed. Use --apply to rebuild.")
            return
        service = RatingAggregationService()
        for resource_id in ids:
            service.recalculate(resource_id)
        self.stdout.write(self.style.SUCCESS(f"Rebuilt {len(ids)} rating summaries."))
