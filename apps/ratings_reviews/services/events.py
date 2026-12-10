import hashlib
import json
import uuid

from apps.ratings_reviews.models import RatingEvent, RatingOutboxEvent


def request_digest(payload):
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode()).hexdigest()


def record_rating_event(
    *,
    key,
    event_type,
    review,
    actor=None,
    metadata=None,
    payload_digest="",
    correlation_id="",
):
    event_id = uuid.uuid5(uuid.NAMESPACE_URL, f"ratings-reviews:{key}")
    digest = payload_digest or request_digest(metadata or {})
    event, created = RatingEvent.objects.get_or_create(
        idempotency_key=key,
        defaults={
            "event_id": event_id,
            "request_digest": digest,
            "resource_id": review.resource_id,
            "review": review,
            "actor_reference": actor.pk if actor else None,
            "event_type": event_type,
            "correlation_id": correlation_id[:100],
            "metadata": metadata or {},
        },
    )
    if created:
        RatingOutboxEvent.objects.get_or_create(
            idempotency_key=key,
            defaults={
                "event_id": event_id,
                "event_type": event_type,
                "resource_id": review.resource_id,
                "correlation_id": correlation_id[:100],
                "payload": {
                    "event_id": str(event_id),
                    "event_type": event_type,
                    "resource_id": str(review.resource_id),
                    "review_id": str(review.pk),
                    **(metadata or {}),
                },
            },
        )
    return event
