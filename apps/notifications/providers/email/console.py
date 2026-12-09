import uuid


class ConsoleEmailProvider:
    name = "console-email"
    capabilities = {
        "delivery_receipts": False,
        "message_lookup": False,
        "idempotency": True,
        "cancellation": False,
    }

    def send(self, *, destination, subject, text, html="", headers=None):
        return {
            "provider_message_reference": f"console-email-{uuid.uuid4().hex}",
            "accepted": True,
            "metadata": {
                "destination_domain": destination.rsplit("@", 1)[-1]
                if "@" in destination
                else "invalid"
            },
        }
