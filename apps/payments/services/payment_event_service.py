import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.payments.models import PaymentEventOutbox


class PaymentEventService:
    @transaction.atomic
    def publish(self, *, event_type, idempotency_key, aggregate_reference, payload, correlation_id=""):
        event_id = uuid.UUID(str(payload.get("event_id") or uuid.uuid4()))
        event, _ = PaymentEventOutbox.objects.get_or_create(
            idempotency_key=idempotency_key,
            defaults={
                "event_id": event_id,
                "event_type": event_type,
                "aggregate_reference": aggregate_reference,
                "correlation_id": correlation_id,
                "payload": {**payload, "event_id": str(event_id), "schema_version": 1},
                "available_at": timezone.now(),
            },
        )
        return event

    @staticmethod
    def backoff_seconds(attempt):
        return min(3600, 2 ** min(max(attempt, 0), 10))

    @staticmethod
    def schedule_retry(event):
        event.attempts += 1
        event.status = "dead_letter" if event.attempts >= 8 else "pending"
        event.available_at = timezone.now() + timedelta(
            seconds=PaymentEventService.backoff_seconds(event.attempts)
        )
        event.save(
            update_fields=("attempts", "status", "available_at", "updated_at")
        )
