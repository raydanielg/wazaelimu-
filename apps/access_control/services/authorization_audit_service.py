from apps.access_control.models import AuthorizationAuditEvent
from apps.core.middleware.request_context_middleware import get_correlation_id
from apps.core.services.audit_service import sanitize_metadata


class AuthorizationAuditService:
    def record(self, action, actor=None, target_user=None, role=None, permission=None, scope_type="", scope_id=None, result="success", reason="", metadata=None):
        return AuthorizationAuditEvent.objects.create(
            actor=actor if getattr(actor, "is_authenticated", False) else None,
            target_user=target_user if getattr(target_user, "is_authenticated", False) else None,
            action=action,
            role=role,
            permission=permission,
            scope_type=scope_type or "",
            scope_id=scope_id,
            result=result,
            reason=reason,
            correlation_id=get_correlation_id() or "",
            safe_metadata=sanitize_metadata(metadata or {}),
        )
