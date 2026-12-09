from django.conf import settings
from django.core.mail import EmailMultiAlternatives


class SMTPProvider:
    name = "smtp"
    capabilities = {
        "delivery_receipts": False,
        "message_lookup": False,
        "idempotency": False,
        "cancellation": False,
    }

    def send(self, *, destination, subject, text, html="", headers=None):
        msg = EmailMultiAlternatives(
            subject,
            text,
            getattr(settings, "DEFAULT_FROM_EMAIL", None),
            [destination],
            headers=headers or {},
        )
        if html:
            msg.attach_alternative(html, "text/html")
        msg.send(fail_silently=False)
        return {
            "provider_message_reference": msg.extra_headers.get("Message-ID", ""),
            "accepted": True,
            "metadata": {},
        }
