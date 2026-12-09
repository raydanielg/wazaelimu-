from typing import Any

from apps.core.middleware.request_context_middleware import get_correlation_id
from apps.core.models import ConfigurationAuditEvent

_SENSITIVE_MARKERS = ("password", "secret", "token", "private_key", "credential")
MAX_METADATA_DEPTH = 5
MAX_STRING_LENGTH = 300


def sanitize_metadata(value: Any, depth: int = 0):
    if depth > MAX_METADATA_DEPTH:
        return "[truncated]"
    if isinstance(value, dict):
        sanitized = {}
        for key, child in value.items():
            key_text = str(key)
            if any(marker in key_text.lower() for marker in _SENSITIVE_MARKERS):
                sanitized[key_text] = "[redacted]"
            else:
                sanitized[key_text] = sanitize_metadata(child, depth + 1)
        return sanitized
    if isinstance(value, list):
        return [sanitize_metadata(item, depth + 1) for item in value[:50]]
    if isinstance(value, str) and len(value) > MAX_STRING_LENGTH:
        return value[:MAX_STRING_LENGTH] + "…"
    return value


class ConfigurationAuditService:
    def record(
        self,
        *,
        action,
        object_type,
        object_id,
        actor=None,
        metadata=None,
        source_ip=None,
        correlation_id=None,
    ):
        return ConfigurationAuditEvent.objects.create(
            actor=actor if getattr(actor, "is_authenticated", False) else None,
            action=action,
            object_type=object_type,
            object_id=str(object_id),
            safe_metadata=sanitize_metadata(metadata or {}),
            correlation_id=correlation_id or get_correlation_id() or "",
            source_ip=source_ip,
        )

    def record_configuration_change(self, **kwargs):
        return self.record(object_type="platform_setting", **kwargs)

    def record_module_change(self, **kwargs):
        return self.record(object_type="module_registry", **kwargs)

    def record_feature_flag_change(self, **kwargs):
        return self.record(object_type="feature_flag", **kwargs)

    def record_maintenance_change(self, **kwargs):
        return self.record(object_type="maintenance_window", **kwargs)
