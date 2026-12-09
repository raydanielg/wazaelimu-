from apps.identity.models import AuthSession


def sessions_for_user(user):
    return AuthSession.objects.filter(user=user).order_by("-last_activity_at")


def active_session_by_identifier(session_identifier):
    return AuthSession.objects.filter(
        session_identifier=session_identifier, status="active"
    ).first()
