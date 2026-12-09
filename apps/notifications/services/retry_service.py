from django.utils import timezone

from apps.notifications.models import NotificationDeliveryAttempt, NotificationOutbox


class RetryService:
    def eligible(self):
        return NotificationDeliveryAttempt.objects.filter(
            status="failed",
            error_code__in=(
                "provider_timeout",
                "rate_limited",
                "provider_unavailable",
                "temporary_network_failure",
            ),
            attempt_number__lt=5,
        )

    def retry(self, attempt):
        attempt.status = "queued"
        attempt.next_retry_at = timezone.now()
        attempt.save()
        row = NotificationOutbox.objects.filter(delivery_attempt=attempt).first()
        if row:
            row.status = "pending"
            row.next_attempt_at = timezone.now()
            row.processed_at = None
            row.save()
        return attempt

    def retry_eligible(self, limit=100):
        return [self.retry(x) for x in self.eligible()[:limit]]
