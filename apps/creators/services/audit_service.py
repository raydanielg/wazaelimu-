from apps.core.middleware.request_context_middleware import get_correlation_id
from apps.creators.models import CreatorOnboardingEvent


def record_event(event_type, actor=None, subject_user=None, obj=None, previous_status="", new_status="", reason_code="", reason="", metadata=None):
    return CreatorOnboardingEvent.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        subject_user=subject_user,
        event_type=event_type,
        target_type=obj._meta.label_lower if obj is not None else "",
        target_id=getattr(obj, "id", None),
        previous_status=previous_status or "",
        new_status=new_status or "",
        reason_code=reason_code or "",
        reason=(reason or "")[:1000],
        correlation_id=get_correlation_id() or "",
        safe_metadata=metadata or {},
    )
