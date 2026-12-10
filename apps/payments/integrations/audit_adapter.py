from apps.core.middleware.request_context_middleware import get_correlation_id
from apps.core.models import ConfigurationAuditEvent
from apps.payments.services.security import safe_json


class PaymentAuditAdapter:
    def record(self, *, action, object_type, object_id, actor=None, metadata=None, correlation_id=""):
        return ConfigurationAuditEvent.objects.create(
            actor=actor if getattr(actor, "is_authenticated", False) else None,
            action=action,
            object_type=object_type,
            object_id=str(object_id)[:100],
            safe_metadata=safe_json(metadata or {}),
            correlation_id=correlation_id or get_correlation_id() or "",
        )
