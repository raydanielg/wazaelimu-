import uuid

from django.utils import timezone

from apps.sharing_embedding.models import SharingOutboxEvent


def emit_share_event(*, key, resource_id, event_type, payload=None):
    event_id = uuid.uuid5(uuid.NAMESPACE_URL, f"sharing-embedding:{key}")
    return SharingOutboxEvent.objects.get_or_create(
        idempotency_key=key,
        defaults={
            "event_id": event_id,
            "resource_id": resource_id,
            "event_type": event_type,
            "payload": {"event_id": str(event_id), **(payload or {})},
            "available_at": timezone.now(),
        },
    )[0]
