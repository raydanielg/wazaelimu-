import json
import logging
import urllib.request
from urllib.parse import urlparse

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail

from apps.identity.models import User

logger = logging.getLogger(__name__)

SECURITY_NOTIFICATION_MESSAGES = {
    "password_changed": "Your Waza Elimu password was changed.",
    "password_reset_completed": "Your Waza Elimu password was reset.",
    "mfa_enabled": "Multi-factor authentication was enabled on your Waza Elimu account.",
    "mfa_disabled": "Multi-factor authentication was disabled on your Waza Elimu account.",
    "contact_changed": "A contact identifier on your Waza Elimu account was changed.",
    "suspicious_login": "Suspicious authentication activity was detected on your Waza Elimu account.",
    "account_locked": "Your Waza Elimu account was temporarily locked after failed sign-in attempts.",
}


@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def send_identity_security_notification_task(self, user_id, event_type, destination_override=None):
    user = User.objects.filter(pk=user_id).first()
    message = SECURITY_NOTIFICATION_MESSAGES.get(event_type)
    if user is None or message is None:
        return {"sent": False, "reason": "not_applicable"}
    try:
        if (
            settings.DEBUG or getattr(settings, "IDENTITY_OTP_CONSOLE_DELIVERY", False)
        ) and getattr(settings, "ENVIRONMENT", "development") != "production":
            logger.info(
                "Development security notification user=%s event_type=%s", user.id, event_type
            )
        else:
            destination = destination_override or user.email or user.phone_number
            if destination and "@" in destination:
                send_mail(
                    "Waza Elimu security notification",
                    message,
                    None,
                    [destination],
                    fail_silently=False,
                )
            elif destination and getattr(settings, "IDENTITY_SMS_WEBHOOK_URL", ""):
                if urlparse(settings.IDENTITY_SMS_WEBHOOK_URL).scheme != "https":
                    raise RuntimeError("SMS delivery webhook must use HTTPS.")
                payload = json.dumps(
                    {
                        "destination": destination,
                        "message": message,
                        "purpose": "security_notification",
                    }
                ).encode()
                request = urllib.request.Request(  # noqa: S310
                    settings.IDENTITY_SMS_WEBHOOK_URL,
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                token = getattr(settings, "IDENTITY_SMS_API_TOKEN", "")
                if token:
                    request.add_header("Authorization", f"Bearer {token}")
                with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
                    if response.status >= 400:
                        raise RuntimeError(f"SMS provider returned HTTP {response.status}")
    except Exception as exc:
        logger.exception(
            "Security notification delivery failed",
            extra={"user_id": str(user_id), "event_type": event_type},
        )
        raise self.retry(exc=exc) from exc
    return {"sent": True, "event_type": event_type}
