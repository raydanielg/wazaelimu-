from celery import shared_task
from django.db import transaction
from django.utils import timezone

from apps.notifications.models import NotificationOutbox
from apps.notifications.services.delivery_service import DeliveryService


@shared_task(name="notifications.process_outbox")
def process_outbox(limit=50):
    now = timezone.now()
    processed = 0
    ids = list(
        NotificationOutbox.objects.filter(status="pending", next_attempt_at__lte=now)
        .order_by("next_attempt_at")
        .values_list("id", flat=True)[:limit]
    )
    for oid in ids:
        with transaction.atomic():
            row = (
                NotificationOutbox.objects.select_for_update(skip_locked=True)
                .filter(id=oid, status="pending")
                .first()
            )
            if not row:
                continue
            row.status = "processing"
            row.locked_at = now
            row.attempts += 1
            row.save()
        try:
            attempt = DeliveryService().process_attempt(row.delivery_attempt)
            if attempt.status == "failed" and attempt.attempt_number < 5:
                row.status = "retry_scheduled"
                row.next_attempt_at = attempt.next_retry_at or timezone.now() + timezone.timedelta(
                    seconds=60
                )
            elif attempt.status == "failed":
                row.status = "dead_letter"
                attempt.status = "dead_letter"
                attempt.save(update_fields=("status", "updated_at"))
            else:
                row.status = "completed"
            row.processed_at = timezone.now()
        except Exception:
            row.status = "retry_scheduled" if row.attempts < 5 else "dead_letter"
            row.next_attempt_at = timezone.now() + timezone.timedelta(
                seconds=DeliveryService().retry_delay(row.attempts)
            )
            row.last_error_code = "processing_error"
        row.locked_at = None
        row.save()
        processed += 1
    return {"processed": processed}
