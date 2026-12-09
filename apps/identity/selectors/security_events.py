from apps.identity.models import SecurityEvent


def security_events_for_user(user):
    return SecurityEvent.objects.filter(user=user).order_by("-occurred_at")
