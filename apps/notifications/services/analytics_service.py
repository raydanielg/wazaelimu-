from django.db.models import Count

from apps.notifications.models import (
    NotificationDeliveryAttempt,
    NotificationMessage,
    NotificationOutbox,
)


class AnalyticsService:
    def dashboard(self):
        return {
            "messages": dict(
                NotificationMessage.objects.values("status")
                .annotate(count=Count("id"))
                .values_list("status", "count")
            ),
            "deliveries_by_channel": list(
                NotificationDeliveryAttempt.objects.values("channel", "status").annotate(
                    count=Count("id")
                )
            ),
            "outbox_backlog": NotificationOutbox.objects.filter(
                status__in=("pending", "retry_scheduled")
            ).count(),
            "dead_letters": NotificationOutbox.objects.filter(status="dead_letter").count(),
        }
