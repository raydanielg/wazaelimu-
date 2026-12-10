from apps.core.middleware.request_context_middleware import get_correlation_id
from apps.core.models import ConfigurationAuditEvent


class ConsumptionAudit:
    def record(self, *, action, user=None, object_type="", object_id=None, metadata=None):
        return ConfigurationAuditEvent.objects.create(
            actor=user if getattr(user, "is_authenticated", False) else None,
            action=action,
            object_type=object_type,
            object_id=str(object_id or ""),
            safe_metadata=metadata or {},
            correlation_id=get_correlation_id() or "",
        )
