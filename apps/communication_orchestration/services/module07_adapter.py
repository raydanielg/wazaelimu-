from django.conf import settings
from django.utils import timezone

from apps.notifications.exceptions import NotificationValidationError
from apps.notifications.models import NotificationEventDefinition, NotificationTemplate
from apps.notifications.services.notification_service import NotificationService


class Module07HandoffAdapter:
    """In-process contract only; delivery remains owned and reported by Module 07."""

    def submit(self, intent):
        if not getattr(settings, "COMMUNICATION_ORCHESTRATION_MODULE07_HANDOFF_ENABLED", False):
            return {"status": "blocked", "reason": "MODULE_07_NOT_READY"}
        owner = intent.execution.workflow.source_module
        if not NotificationEventDefinition.objects.filter(
            event_code=intent.template_key, owning_module=owner, is_active=True
        ).exists() or not NotificationTemplate.objects.filter(
            code=intent.template_key, owning_module=owner, status="published"
        ).exists():
            return {"status": "blocked", "reason": "MODULE_07_NOT_READY"}
        try:
            result = NotificationService().dispatch(
                event_code=intent.template_key,
                recipient=intent.recipient,
                context=intent.safe_context_payload,
                idempotency_key=intent.idempotency_key,
                source_module=intent.execution.workflow.source_module,
                source_event_id=str(intent.execution.source_event.source_event_id),
            )
        except NotificationValidationError:
            return {"status": "permanent_failure", "reason": "MODULE_07_REJECTED"}
        except Exception:
            return {"status": "retryable_failure", "reason": "MODULE_07_UNAVAILABLE"}
        if isinstance(result, dict):
            return {"status": "suppressed", "reason": result.get("reason", "SUPPRESSED")}
        return {
            "status": "accepted",
            "notification_reference": result.notification_reference,
            "accepted_at": timezone.now(),
        }
