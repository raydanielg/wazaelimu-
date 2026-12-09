from datetime import timedelta

from django.utils import timezone

from apps.identity.exceptions import AccountStateError


def require_recent_authentication(request, minutes=30):
    session = getattr(request, "auth_session", None)
    if session is None or session.created_at < timezone.now() - timedelta(minutes=minutes):
        raise AccountStateError(
            "Recent authentication is required for this sensitive action.",
            code="RECENT_AUTH_REQUIRED",
            status_code=403,
        )
    return True
