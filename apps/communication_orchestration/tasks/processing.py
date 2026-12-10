import logging

from celery import shared_task

from apps.communication_orchestration.models import WorkflowEventInbox
from apps.communication_orchestration.services.engine import (
    CommunicationEventIngestionService,
)
from apps.communication_orchestration.services.event_catalog import (
    TRUSTED_PAYMENT_EVENTS,
)
from apps.communication_orchestration.services.intents import CommunicationIntentService
from apps.payments.models import PaymentEventOutbox

logger = logging.getLogger(__name__)


@shared_task(name="communication_orchestration.ingest_payment_events")
def ingest_payment_events(limit=100):
    seen = WorkflowEventInbox.objects.filter(source_module="payments").values_list(
        "source_event_id", flat=True
    )
    rows = PaymentEventOutbox.objects.filter(
        event_type__in=TRUSTED_PAYMENT_EVENTS
    ).exclude(event_id__in=seen).order_by("available_at")[:limit]
    processed = 0
    service = CommunicationEventIngestionService()
    for row in rows:
        try:
            service.ingest_payment_event(
                source_event_id=row.event_id,
                event_type=row.event_type,
                correlation_id=row.correlation_id,
            )
            processed += 1
        except Exception:
            logger.exception("Communication orchestration failed to consume payment event.")
    return {"processed": processed}


@shared_task(name="communication_orchestration.process_pending_intents")
def process_pending_intents(limit=50):
    return {"processed": CommunicationIntentService().process_pending(limit)}
