from apps.core.services.audit_service import sanitize_metadata
from apps.notifications.models import NotificationAuditEvent


class NotificationAuditService:
    def record(
        self,
        *,
        actor=None,
        action,
        subject_user=None,
        message=None,
        metadata=None,
        correlation_id="",
    ):
        return NotificationAuditEvent.objects.create(
            actor=actor,
            subject_user=subject_user,
            message=message,
            action=action,
            safe_metadata=sanitize_metadata(metadata or {}),
            correlation_id=correlation_id or "",
        )
