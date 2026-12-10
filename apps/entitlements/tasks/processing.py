from celery import shared_task
from django.db.models import Subquery
from django.utils import timezone

from apps.entitlements.models import EntitlementEventInbox, EntitlementOutboxEvent, LibraryEntry
from apps.entitlements.services.grants import EntitlementGrantService
from apps.entitlements.services.lifecycle import (
    EntitlementLifecycleService,
    EntitlementRefundService,
    ResourceRestrictionService,
)


@shared_task(name="entitlements.expire_due")
def expire_entitlements_task():
    return EntitlementLifecycleService().expire_due()


@shared_task(name="entitlements.process_payment_events")
def process_payment_events_task():
    processed_ids = EntitlementEventInbox.objects.filter(
        source_module="payments",
        processing_status__in=("processed", "integrity_conflict", "rejected"),
    ).values("source_event_id")
    from apps.payments.models import PaymentEventOutbox

    event_ids = PaymentEventOutbox.objects.filter(
        event_type="payment.captured",
        created_at__lte=timezone.now(),
    ).exclude(event_id__in=Subquery(processed_ids)).order_by("created_at").values_list(
        "event_id", flat=True
    )[:200]
    results = [EntitlementGrantService().process_payment_event(event_id) for event_id in event_ids]
    return {"scanned": len(results), "failed": sum(r["processing_status"] == "failed" for r in results)}


@shared_task(name="entitlements.process_refund_events")
def process_refund_events_task():
    processed_ids = EntitlementEventInbox.objects.filter(
        source_module="payments",
        processing_status__in=("processed", "integrity_conflict", "rejected"),
    ).values("source_event_id")
    from apps.payments.models import PaymentEventOutbox

    event_ids = PaymentEventOutbox.objects.filter(event_type="refund.completed").exclude(
        event_id__in=Subquery(processed_ids)
    ).order_by("created_at").values_list("event_id", flat=True)[:200]
    results = [
        EntitlementRefundService().process_payment_event(event_id) for event_id in event_ids
    ]
    return {"scanned": len(results)}


@shared_task(name="entitlements.process_resource_events")
def process_resource_events_task():
    processed_ids = EntitlementEventInbox.objects.filter(
        source_module="resources", processing_status="processed"
    ).values("source_event_id")
    from apps.resources.models import ResourceEvent

    event_ids = ResourceEvent.objects.filter(
        event_type__in=ResourceRestrictionService.EVENT_TYPES
    ).exclude(event_id__in=Subquery(processed_ids)).order_by("occurred_at").values_list(
        "event_id", flat=True
    )[:200]
    results = [
        ResourceRestrictionService().process_resource_event(event_id) for event_id in event_ids
    ]
    return {"scanned": len(results)}


@shared_task(name="entitlements.verify_library_projection")
def verify_library_projection_task():
    from apps.entitlements.services.library import LibraryProjectionService

    entries = list(
        LibraryEntry.objects.select_related("entitlement").order_by("last_synced_at")[:200]
    )
    LibraryProjectionService().refresh_page(entries)
    return len(entries)


@shared_task(name="entitlements.retry_outbox")
def retry_entitlement_outbox_task():
    # Consumers are registered by downstream modules; retain events until a consumer exists.
    return EntitlementOutboxEvent.objects.filter(status="pending").count()
