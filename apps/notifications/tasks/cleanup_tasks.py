from celery import shared_task
from django.utils import timezone

from apps.notifications.models import (
    NotificationDeliveryAttempt,
    NotificationMessage,
    NotificationOutbox,
)


@shared_task(name="notifications.cleanup_expired")
def cleanup_expired():
    n = NotificationMessage.objects.filter(
        expires_at__lt=timezone.now(), status__in=("accepted", "queued", "processing")
    ).update(status="expired")
    stale = NotificationOutbox.objects.filter(
        status="processing", locked_at__lt=timezone.now() - timezone.timedelta(minutes=10)
    ).update(status="pending", locked_at=None)
    attempts = NotificationDeliveryAttempt.objects.filter(
        status="processing", updated_at__lt=timezone.now() - timezone.timedelta(minutes=10)
    ).update(status="queued")
    return {
        "expired_messages": n,
        "stale_claims_recovered": stale,
        "stale_attempts_recovered": attempts,
    }
