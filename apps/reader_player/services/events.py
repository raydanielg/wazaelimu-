import hashlib
import json
import uuid

from django.utils import timezone

from apps.reader_player.models import ConsumptionOutboxEvent


def emit_consumption_event(*, key, event_type, aggregate_reference, payload, correlation_id=""):
    event_id = uuid.uuid5(uuid.NAMESPACE_URL, f"reader-player:{key}")
    body = {"event_id": str(event_id), "event_type": event_type, **payload}
    return ConsumptionOutboxEvent.objects.get_or_create(
        idempotency_key=key,
        defaults={
            "event_id": event_id,
            "event_type": event_type,
            "aggregate_reference": str(aggregate_reference),
            "correlation_id": correlation_id or "",
            "payload": body,
            "available_at": timezone.now(),
        },
    )[0]


def progress_digest(payload):
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()
