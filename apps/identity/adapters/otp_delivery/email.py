from django.core.mail import send_mail

from .base import OTPDeliveryAdapter


class EmailOTPDeliveryAdapter(OTPDeliveryAdapter):
    def send(self, destination: str, code: str, purpose: str):
        send_mail(
            "Waza Elimu verification code",
            f"Your verification code is {code}. It expires shortly.",
            None,
            [destination],
            fail_silently=False,
        )
        return True
