from apps.moderation.models import ModerationEvent


class ReviewModerationIntegration:
    """Record review-specific lifecycle decisions in Module 11's event stream."""

    def record(
        self, *, event_type, review, actor=None, reason_code="", reason="", correlation_id=""
    ):
        return ModerationEvent.objects.create(
            moderation_case=None,
            actor=actor,
            event_type=f"ugc_review.{event_type}",
            payload={
                "review_id": str(review.pk),
                "resource_id": str(review.resource_id),
                "reason_code": reason_code[:80],
                "reason": reason[:300],
            },
            correlation_id=correlation_id[:100],
        )
