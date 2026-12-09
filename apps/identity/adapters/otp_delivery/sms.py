import json
import urllib.request
from urllib.parse import urlparse

from django.conf import settings

from .base import OTPDeliveryAdapter


class SMSOTPDeliveryAdapter(OTPDeliveryAdapter):
    """Provider-independent SMS webhook adapter.

    Configure IDENTITY_SMS_WEBHOOK_URL and optionally IDENTITY_SMS_API_TOKEN for the
    deployment's SMS provider bridge. The bridge owns provider-specific credentials.
    """

    def send(self, destination: str, code: str, purpose: str) -> None:
        url = getattr(settings, "IDENTITY_SMS_WEBHOOK_URL", "")
        if not url:
            raise RuntimeError("SMS delivery webhook is not configured.")
        if urlparse(url).scheme != "https":
            raise RuntimeError("SMS delivery webhook must use HTTPS.")
        payload = json.dumps(
            {"destination": destination, "code": code, "purpose": purpose}
        ).encode()
        request = urllib.request.Request(  # noqa: S310
            url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
        )
        token = getattr(settings, "IDENTITY_SMS_API_TOKEN", "")
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            if response.status >= 400:
                raise RuntimeError(f"SMS provider returned HTTP {response.status}")
