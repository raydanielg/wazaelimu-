from django.utils import timezone

from apps.commerce.models import CommerceOutboxEvent
from apps.core.middleware.request_context_middleware import get_correlation_id


class CommerceEventService:
    def record(self, *, event_type, idempotency_key, payload, order=None):
        return CommerceOutboxEvent.objects.get_or_create(
            idempotency_key=idempotency_key,
            defaults={
                "event_type": event_type,
                "correlation_id": get_correlation_id() or "",
                "order": order,
                "payload": payload,
                "occurred_at": timezone.now(),
            },
        )[0]
