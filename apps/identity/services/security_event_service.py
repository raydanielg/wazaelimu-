from apps.core.middleware.request_context_middleware import get_correlation_id
from apps.core.services.audit_service import sanitize_metadata
from apps.identity.models import SecurityEvent


class SecurityEventService:
    def record_event(
        self,
        event_type,
        user=None,
        request=None,
        session=None,
        status="success",
        severity="info",
        metadata=None,
    ):
        event = SecurityEvent.objects.create(
            user=user if getattr(user, "is_authenticated", False) else None,
            event_type=event_type,
            event_status=status,
            severity=severity,
            ip_address=request.META.get("REMOTE_ADDR") if request else None,
            session=session,
            correlation_id=get_correlation_id() or "",
            safe_metadata=sanitize_metadata(metadata or {}),
        )
        notifiable = {
            "password_changed",
            "password_reset_completed",
            "mfa_enabled",
            "mfa_disabled",
            "contact_changed",
            "suspicious_login",
            "account_locked",
        }
        if event.user_id and event_type in notifiable:
            from django.db import transaction

            from apps.identity.tasks.notification_tasks import (
                send_identity_security_notification_task,
            )

            transaction.on_commit(
                lambda: send_identity_security_notification_task.delay(
                    str(event.user_id), event_type
                )
            )
        return event

    def record_login_success(self, user, request=None, session=None):
        return self.record_event("login_success", user, request, session)

    def record_login_failure(self, user=None, request=None, metadata=None):
        return self.record_event(
            "login_failed", user, request, status="failure", severity="warning", metadata=metadata
        )

    def record_suspicious_activity(self, user=None, request=None, metadata=None):
        return self.record_event(
            "suspicious_login", user, request, status="warning", severity="high", metadata=metadata
        )

    def get_security_history(self, user):
        return SecurityEvent.objects.filter(user=user).order_by("-occurred_at")
