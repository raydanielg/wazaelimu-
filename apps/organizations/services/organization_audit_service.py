from apps.core.middleware.request_context_middleware import get_correlation_id
from apps.core.services.audit_service import sanitize_metadata
from apps.organizations.models import OrganizationAuditEvent


class OrganizationAuditService:
    def record(
        self,
        action,
        *,
        actor=None,
        subject_user=None,
        obj=None,
        organization=None,
        institution=None,
        branch=None,
        previous_state=None,
        new_state=None,
        reason_code="",
        reason="",
        metadata=None,
        correlation_id=None,
    ):
        if obj is not None:
            object_type = obj._meta.label_lower
            object_id = getattr(obj, "id", None)
            organization = organization or getattr(obj, "organization", None)
            institution = institution or getattr(obj, "institution", None)
            branch = branch or (obj if obj._meta.model_name == "branch" else None)
            if obj._meta.model_name == "organization":
                organization = obj
            if obj._meta.model_name == "institution":
                institution = obj
                organization = organization or getattr(obj, "organization", None)
        else:
            object_type = ""
            object_id = None
        return OrganizationAuditEvent.objects.create(
            actor=actor if getattr(actor, "is_authenticated", False) else None,
            subject_user=subject_user,
            organization=organization,
            institution=institution,
            branch=branch,
            object_type=object_type,
            object_id=object_id,
            action=action,
            previous_state=sanitize_metadata(previous_state or {}),
            new_state=sanitize_metadata(new_state or {}),
            reason_code=reason_code[:80],
            reason=(reason or "")[:1000],
            correlation_id=correlation_id or get_correlation_id() or "",
            safe_metadata=sanitize_metadata(metadata or {}),
        )
