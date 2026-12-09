import json
import urllib.request
import uuid
from urllib.parse import urlparse

from django.conf import settings


class ConsoleSMSProvider:
    name = "console-sms"
    capabilities = {
        "delivery_receipts": False,
        "message_lookup": False,
        "idempotency": True,
        "cancellation": False,
    }

    def send(self, *, destination, text, sender=None):
        return {
            "provider_message_reference": f"console-sms-{uuid.uuid4().hex}",
            "accepted": True,
            "metadata": {
                "segments": max(1, (len(text) + 152) // 153),
                "unicode": any(ord(c) > 127 for c in text),
            },
        }


class WebhookSMSProvider:
    """Generic HTTPS SMS bridge for deployments with a provider-specific gateway."""

    name = "sms-webhook"
    capabilities = {
        "delivery_receipts": True,
        "message_lookup": False,
        "idempotency": True,
        "cancellation": False,
    }

    def send(self, *, destination, text, sender=None, idempotency_key=None):
        url = getattr(settings, "NOTIFICATION_SMS_WEBHOOK_URL", "")
        if not url:
            raise RuntimeError("SMS provider webhook is not configured.")
        if urlparse(url).scheme != "https":
            raise RuntimeError("SMS provider webhook must use HTTPS.")
        payload = json.dumps(
            {
                "destination": destination,
                "text": text,
                "sender": sender or getattr(settings, "NOTIFICATION_SMS_SENDER", ""),
                "idempotency_key": idempotency_key or "",
            }
        ).encode()
        request = urllib.request.Request(  # noqa: S310 - scheme is restricted to HTTPS above
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        token = getattr(settings, "NOTIFICATION_SMS_API_TOKEN", "")
        if token:
            request.add_header("Authorization", "Bearer " + token)
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            if response.status >= 400:
                raise RuntimeError("SMS provider rejected the message.")
            body = json.loads(response.read().decode() or "{}")
        return {
            "provider_message_reference": body.get("provider_message_reference", ""),
            "accepted": True,
            "metadata": {"provider_status": body.get("status", "accepted")},
        }
