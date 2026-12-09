from apps.identity.models import User
from apps.notifications.services.identity_delivery_service import IdentityDeliveryService

from .base import OTPDeliveryAdapter


class Module07OTPDeliveryAdapter(OTPDeliveryAdapter):
    """Delivery boundary that routes identity secrets through the centralized engine."""

    def send(self, destination: str, code: str, purpose: str):
        user = None
        if "@" in destination:
            user = User.objects.filter(
                email__iexact=User.objects.normalize_email_identifier(destination)
            ).first()
        if user is None:
            normalized_phone = User.objects.normalize_phone_identifier(destination)
            user = User.objects.filter(phone_number=normalized_phone).first()
        if user is None:
            raise RuntimeError("Identity delivery recipient could not be resolved.")
        notification_purpose = "password_reset" if purpose == "password_reset" else "otp"
        channel = "email" if "@" in destination else "sms"
        from django.utils import timezone

        IdentityDeliveryService().deliver(
            user,
            notification_purpose,
            channel,
            f"Your Waza Elimu verification code is {code}. It expires shortly.",
            timezone.now() + timezone.timedelta(minutes=10),
        )
        return True
