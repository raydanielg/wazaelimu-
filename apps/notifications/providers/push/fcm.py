import uuid


class ConsolePushProvider:
    name = "console-push"
    capabilities = {
        "delivery_receipts": False,
        "message_lookup": False,
        "idempotency": True,
        "cancellation": False,
    }

    def send(self, *, device_token, title, body, data=None):
        return {
            "provider_message_reference": f"console-push-{uuid.uuid4().hex}",
            "accepted": True,
            "metadata": {"payload_keys": sorted((data or {}).keys())},
        }


class FCMProvider:
    name = "fcm"
    capabilities = {
        "delivery_receipts": False,
        "message_lookup": False,
        "idempotency": True,
        "cancellation": False,
    }

    def __init__(self):
        self.configured = False

    def send(self, **kwargs):
        raise RuntimeError("FCM production provider is not configured in this deployment.")
