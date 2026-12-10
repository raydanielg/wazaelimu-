from django.core.management.base import BaseCommand

from apps.ratings_reviews.models import RatingSummary, ResourceReview
from apps.ratings_reviews.services.aggregation import RatingAggregationService


class Command(BaseCommand):
    help = "Compare rating projections with qualifying reviews; writes only with --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        resource_ids = set(ResourceReview.objects.values_list("resource_id", flat=True))
        resource_ids.update(RatingSummary.objects.values_list("resource_id", flat=True))
        service = RatingAggregationService()
        mismatches = []
        for resource_id in resource_ids:
            current = service.public_data(resource_id)
            expected_summary = service.recalculate(resource_id) if options["apply"] else None
            if expected_summary:
                expected = service.public_data(resource_id)
            else:
                from django.db.models import Avg, Count, Q

                rows = ResourceReview.objects.filter(
                    resource_id=resource_id,
                    review_status="published",
                    eligibility_record__status="valid",
                )
                values = rows.aggregate(
                    average=Avg("rating_value"),
                    total=Count("id"),
                    verified=Count("id", filter=Q(verification_status="verified")),
                )
                expected = {
                    "total_ratings": values["total"],
                    "verified_ratings": values["verified"],
                    "average_rating": f'{(values["average"] or 0):.2f}',
                }
            if (
                current["total_ratings"] != expected["total_ratings"]
                or current["verified_ratings"] != expected["verified_ratings"]
                or current["average_rating"] != expected["average_rating"]
            ):
                mismatches.append(str(resource_id))
        self.stdout.write(f"Mismatches: {len(mismatches)}")
        for resource_id in mismatches:
            self.stdout.write(resource_id)
        if mismatches and not options["apply"]:
            self.stdout.write("Dry run: use --apply to rebuild mismatched summaries.")
