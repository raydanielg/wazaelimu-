from django.utils import timezone

from apps.identity.models import User
from apps.notifications.models import NotificationSchedule
from apps.notifications.services.notification_service import NotificationService


class SchedulingService:
    def create(self, actor, event_definition, scheduled_at):
        return NotificationSchedule.objects.create(
            event_definition=event_definition, scheduled_at=scheduled_at, created_by=actor
        )

    def cancel(self, schedule):
        schedule.status = "cancelled"
        schedule.cancelled_at = timezone.now()
        schedule.save()
        return schedule

    def execute_due(self, limit=50):
        count = 0
        for row in NotificationSchedule.objects.filter(
            status="pending", scheduled_at__lte=timezone.now()
        )[:limit]:
            data = row.event_definition
            user = User.objects.filter(id=data.get("recipient_user_id")).first()
            if user:
                NotificationService().dispatch(
                    data["event_code"],
                    user,
                    data.get("context") or {},
                    data.get("idempotency_key") or f"schedule-{row.id}",
                    data.get("source_module", "core"),
                    data.get("source_event_id"),
                )
            row.status = "completed"
            row.executed_at = timezone.now()
            row.save()
            count += 1
        return {"executed": count}
