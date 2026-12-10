from django.core.management.base import BaseCommand

from apps.ratings_reviews.models import RatingIntegrityEvent


class Command(BaseCommand):
    help = "Read-only listing of unresolved rating-integrity signals."

    def add_arguments(self, parser):
        parser.add_argument(
            "--status",
            default="open",
            choices=("open", "reviewed", "cleared", "confirmed"),
        )
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = max(1, min(options["limit"], 1000))
        events = RatingIntegrityEvent.objects.select_related("review").filter(
            status=options["status"]
        ).order_by("-detected_at")[:limit]
        for event in events:
            self.stdout.write(
                f"{event.id} review={event.review_id} resource={event.review.resource_id} "
                f"risk={event.risk_level} reasons={','.join(event.reason_codes)} "
                f"detected_at={event.detected_at.isoformat()}"
            )
