from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.utils import timezone

from apps.ratings_reviews.models import (
    RatingOutboxEvent,
    RatingSummary,
    ResourceReview,
)


class RatingAggregationService:
    def recalculate(self, resource_id, *, correlation_id=""):
        with transaction.atomic():
            summary, _ = RatingSummary.objects.get_or_create(resource_id=resource_id)
            summary = RatingSummary.objects.select_for_update().get(pk=summary.pk)
            qualifying = ResourceReview.objects.filter(
                resource_id=resource_id,
                review_status="published",
                verification_status="verified",
                eligibility_record__status="valid",
            )
            totals = qualifying.aggregate(
                average=Avg("rating_value"),
                total=Count("id"),
                verified=Count("id", filter=Q(verification_status="verified")),
                one=Count("id", filter=Q(rating_value=1)),
                two=Count("id", filter=Q(rating_value=2)),
                three=Count("id", filter=Q(rating_value=3)),
                four=Count("id", filter=Q(rating_value=4)),
                five=Count("id", filter=Q(rating_value=5)),
            )
            average = Decimal(str(totals["average"] or 0)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            summary.average_rating = average
            summary.total_eligible_ratings = totals["total"]
            summary.verified_rating_count = totals["verified"]
            summary.rating_1_count = totals["one"]
            summary.rating_2_count = totals["two"]
            summary.rating_3_count = totals["three"]
            summary.rating_4_count = totals["four"]
            summary.rating_5_count = totals["five"]
            summary.projection_version += 1
            summary.last_calculated_at = timezone.now()
            summary.save()
            key = f"rating.summary_updated:{resource_id}:{summary.projection_version}"
            RatingOutboxEvent.objects.get_or_create(
                idempotency_key=key,
                defaults={
                    "event_type": "rating.summary_updated",
                    "resource_id": resource_id,
                    "correlation_id": correlation_id[:100],
                    "payload": {
                        "resource_id": str(resource_id),
                        "average_rating": str(average),
                        "total_ratings": totals["total"],
                        "distribution": {
                            "1": totals["one"],
                            "2": totals["two"],
                            "3": totals["three"],
                            "4": totals["four"],
                            "5": totals["five"],
                        },
                        "verified_ratings": totals["verified"],
                        "projection_version": summary.projection_version,
                    },
                },
            )
        return summary

    def public_data(self, resource_id):
        summary = RatingSummary.objects.filter(resource_id=resource_id).first()
        if summary is None:
            return {
                "resource_id": str(resource_id),
                "average_rating": "0.00",
                "total_ratings": 0,
                "rating_distribution": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0},
                "verified_ratings": 0,
                "last_updated": None,
            }
        return {
            "resource_id": str(resource_id),
            "average_rating": str(summary.average_rating),
            "total_ratings": summary.total_eligible_ratings,
            "rating_distribution": {
                "1": summary.rating_1_count,
                "2": summary.rating_2_count,
                "3": summary.rating_3_count,
                "4": summary.rating_4_count,
                "5": summary.rating_5_count,
            },
            "verified_ratings": summary.verified_rating_count,
            "last_updated": summary.last_calculated_at,
        }
