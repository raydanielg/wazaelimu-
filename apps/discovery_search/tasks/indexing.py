import hashlib
import json
import logging

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from apps.discovery_search.models import SearchIndexEventReceipt
from apps.discovery_search.services.indexing import SearchIndexService
from apps.resources.models import ResourceEvent

logger = logging.getLogger(__name__)
EVENT_TYPES = {
    "resource.published",
    "resource.suspended",
    "resource.archived",
    "resource.restored_from_moderation",
}


@shared_task(name="discovery_search.index_resource_events")
def index_resource_events(limit=100):
    seen = SearchIndexEventReceipt.objects.filter(status__in=("processed", "conflict")).values_list(
        "source_event_id", flat=True
    )
    events = (
        ResourceEvent.objects.filter(event_type__in=EVENT_TYPES)
        .exclude(event_id__in=seen)
        .order_by("occurred_at")[: max(1, min(limit, 500))]
    )
    processed = 0
    service = SearchIndexService()
    for event in events:
        if not event.resource_id:
            continue
        digest = hashlib.sha256(
            json.dumps(
                {"event_type": event.event_type, "payload": event.payload or {}},
                sort_keys=True,
                separators=(",", ":"),
                default=str,
            ).encode()
        ).hexdigest()
        receipt, created = SearchIndexEventReceipt.objects.get_or_create(
            source_event_id=event.event_id,
            defaults={
                "resource_id": event.resource_id,
                "event_type": event.event_type,
                "payload_digest": digest,
            },
        )
        if not created and receipt.payload_digest != digest:
            receipt.status = "conflict"
            receipt.failure_code = "SOURCE_EVENT_PAYLOAD_CONFLICT"
            receipt.save(update_fields=("status", "failure_code"))
            continue
        try:
            with transaction.atomic():
                service.index_resource(event.resource_id)
                receipt.status = "processed"
                receipt.failure_code = ""
                receipt.processed_at = timezone.now()
                receipt.save(update_fields=("status", "failure_code", "processed_at"))
            processed += 1
        except Exception:
            receipt.status = "failed"
            receipt.failure_code = "INDEXING_FAILED"
            receipt.processed_at = timezone.now()
            receipt.save(update_fields=("status", "failure_code", "processed_at"))
            logger.exception("Discovery index event failed.")
    return {"processed": processed}
