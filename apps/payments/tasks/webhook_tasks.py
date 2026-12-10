from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.payments.models import PaymentAttempt, PaymentEventOutbox, WebhookEvent
from apps.payments.services.webhook_processing_service import WebhookProcessingService


@shared_task(bind=True, name="payments.retry_webhook_events", max_retries=0)
def retry_webhook_events_task(self):
    ids = list(
        WebhookEvent.objects.filter(processing_status__in=("queued", "failed"))
        .order_by("received_at")
        .values_list("pk", flat=True)[:200]
    )
    for event_id in ids:
        process_webhook_event_task.delay(str(event_id))
    return len(ids)


@shared_task(bind=True, name="payments.dispatch_pending_event_outbox", max_retries=0)
def dispatch_pending_event_outbox_task(self):
    ids = list(
        PaymentEventOutbox.objects.filter(
            status="pending",
            available_at__lte=timezone.now(),
            event_type__in=(
                "payment.pending",
                "payment.expired",
                "payment.captured",
                "payment.failed",
                "payment.disputed",
                "refund.completed",
            ),
        )
        .order_by("available_at")
        .values_list("pk", flat=True)[:200]
    )
    for outbox_id in ids:
        dispatch_commerce_payment_event_task.delay(str(outbox_id))
    return len(ids)


@shared_task(bind=True, name="payments.reconcile_ambiguous_attempts", max_retries=0)
def reconcile_ambiguous_attempts_task(self):
    from apps.payments.models import PaymentReconciliationException

    cutoff = timezone.now() - timedelta(
        seconds=int(getattr(settings, "PAYMENTS_AMBIGUOUS_ATTEMPT_AGE_SECONDS", 900))
    )
    attempts = PaymentAttempt.objects.filter(
        reconciliation_required=True,
        status__in=("initiating", "pending", "processing"),
        updated_at__lte=cutoff,
    ).order_by("updated_at")[:200]
    count = 0
    for attempt in attempts:
        PaymentReconciliationException.objects.get_or_create(
            payment_attempt=attempt,
            exception_type="provider_timeout_unresolved",
            status="open",
            defaults={"amount": attempt.amount, "currency": attempt.currency},
        )
        count += 1
    return count


@shared_task(
    bind=True,
    name="payments.process_webhook_event",
    max_retries=6,
    default_retry_delay=5,
)
def process_webhook_event_task(self, event_id):
    try:
        event = WebhookProcessingService().process(event_id)
        if event and event.processing_status == "failed":
            raise RuntimeError("Verified payment webhook processing failed.")
        return str(event.pk) if event else None
    except Exception as exc:
        WebhookEvent.objects.filter(pk=event_id).update(
            retry_count=F("retry_count") + 1,
            processing_status="dead_letter"
            if self.request.retries >= self.max_retries
            else "failed",
        )
        raise self.retry(exc=exc, countdown=min(3600, 5 * (2**self.request.retries))) from exc


@shared_task(
    bind=True,
    name="payments.dispatch_commerce_payment_event",
    max_retries=6,
    default_retry_delay=5,
)
def dispatch_commerce_payment_event_task(self, outbox_id):
    try:
        with transaction.atomic():
            outbox = PaymentEventOutbox.objects.select_for_update().get(pk=outbox_id)
            if outbox.status == "dispatched":
                return str(outbox.event_id)
            payload = outbox.payload
            supported = {
                "payment.pending",
                "payment.expired",
                "payment.captured",
                "payment.failed",
                "payment.disputed",
                "refund.completed",
            }
            if outbox.event_type in supported:
                from apps.payments.integrations.commerce_adapter import CommerceAdapter

                CommerceAdapter.project_verified_event(payload)
            outbox.status = "dispatched"
            outbox.dispatched_at = timezone.now()
            outbox.save(update_fields=("status", "dispatched_at", "updated_at"))
            return str(outbox.event_id)
    except Exception as exc:
        with transaction.atomic():
            outbox = PaymentEventOutbox.objects.select_for_update().filter(pk=outbox_id).first()
            if outbox:
                outbox.attempts += 1
                outbox.status = "dead_letter" if outbox.attempts >= 8 else "pending"
                outbox.available_at = timezone.now() + timedelta(
                    seconds=min(3600, 2 ** min(outbox.attempts, 10))
                )
                outbox.last_error_code = "commerce_projection_failed"
                outbox.save(
                    update_fields=(
                        "attempts",
                        "status",
                        "available_at",
                        "last_error_code",
                        "updated_at",
                    )
                )
        raise self.retry(exc=exc, countdown=min(3600, 5 * (2**self.request.retries))) from exc
