import hashlib
import hmac

from django.conf import settings
from django.utils import timezone

from apps.notifications.exceptions import NotificationPermissionDenied, NotificationValidationError
from apps.notifications.models import NotificationDeliveryAttempt, NotificationProviderEvent


class ProviderCallbackService:
    def verify(self, provider, body, signature, timestamp=None):
        secrets = getattr(settings, "NOTIFICATION_WEBHOOK_SECRETS", {})
        secret = secrets.get(provider)
        if not secret:
            raise NotificationPermissionDenied("Provider webhook is not configured.")
        expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature or ""):
            raise NotificationPermissionDenied("Invalid webhook signature.")
        if timestamp is not None:
            try:
                ts = timezone.datetime.fromtimestamp(float(timestamp), tz=timezone.utc)
            except (TypeError, ValueError, OverflowError) as exc:
                raise NotificationPermissionDenied("Invalid webhook timestamp.") from exc
            age = abs((timezone.now() - ts).total_seconds())
            if age > 300:
                raise NotificationPermissionDenied("Stale webhook timestamp.")

    def process(self, provider, payload):
        eid = payload.get("event_id")
        ref = payload.get("provider_message_reference", "")
        status = payload.get("status", "")
        if not eid or not ref:
            raise NotificationValidationError(
                "Provider event ID and message reference are required."
            )
        event, created = NotificationProviderEvent.objects.get_or_create(
            provider=provider,
            provider_event_id=eid,
            defaults={
                "provider_message_reference": ref,
                "event_type": status,
                "normalized_status": status,
                "payload_hash": hashlib.sha256(str(payload).encode()).hexdigest(),
                "safe_metadata": {"status": status},
            },
        )
        if not created:
            return {"duplicate": True}
        att = NotificationDeliveryAttempt.objects.filter(
            provider=provider, provider_message_reference=ref
        ).first()
        if (
            att
            and att.status != "delivered"
            and status in {"delivered", "failed", "bounced", "complained"}
        ):
            att.status = "delivered" if status == "delivered" else "failed"
            att.delivered_at = timezone.now() if status == "delivered" else None
            att.failed_at = timezone.now() if status != "delivered" else None
            att.error_code = "" if status == "delivered" else status
            att.save()
        event.processed_at = timezone.now()
        event.save()
        return {"processed": bool(att)}
