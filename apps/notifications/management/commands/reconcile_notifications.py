from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.notifications.models import NotificationDeliveryAttempt, NotificationOutbox


class Command(BaseCommand):
    def handle(self, *a, **k):
        report = {
            "unknown_deliveries": NotificationDeliveryAttempt.objects.filter(
                status="unknown"
            ).count(),
            "stuck_outbox": NotificationOutbox.objects.filter(
                status="processing", locked_at__lt=timezone.now() - timezone.timedelta(minutes=10)
            ).count(),
            "retryable_failures": NotificationDeliveryAttempt.objects.filter(
                status="failed", attempt_number__lt=5
            ).count(),
        }
        self.stdout.write(str(report))
