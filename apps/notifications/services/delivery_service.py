import secrets

from django.db import transaction
from django.utils import timezone

from apps.identity.services.utils import decrypt_value
from apps.notifications.models import NotificationDeliveryAttempt
from apps.notifications.services.provider_service import provider_for

TEMPORARY = {
    "temporary_network_failure",
    "provider_timeout",
    "rate_limited",
    "provider_unavailable",
}


class DeliveryService:
    def render_payload(self, attempt):
        msg = attempt.notification_message
        if (
            attempt.payload_ciphertext
            and attempt.payload_expires_at
            and attempt.payload_expires_at > timezone.now()
        ):
            return decrypt_value(attempt.payload_ciphertext)
        return msg.in_app_body_snapshot or str(msg.safe_context)

    def destination(self, attempt):
        u = attempt.notification_message.recipient_user
        if attempt.channel == "email":
            return u.email
        if attempt.channel == "sms":
            return u.phone_number
        if attempt.channel == "push":
            d = u.notification_devices.filter(is_active=True).first()
            return d.get_token() if d else None
        return str(u.id)

    def process_attempt(self, attempt):
        now = timezone.now()
        with transaction.atomic():
            attempt = NotificationDeliveryAttempt.objects.select_for_update().get(pk=attempt.pk)
            if attempt.status not in {"pending", "queued"}:
                return attempt
            attempt.status = "processing"
            attempt.attempt_number = max(1, attempt.attempt_number)
            attempt.save(update_fields=("status", "attempt_number", "updated_at"))
        if (
            attempt.notification_message.expires_at
            and attempt.notification_message.expires_at < now
        ):
            attempt.status = "expired"
            attempt.failed_at = now
            attempt.error_code = "expired_message"
            attempt.save()
            return attempt
        if attempt.channel == "in_app":
            attempt.status = "delivered"
            attempt.delivered_at = now
            attempt.save()
            self.update_message(attempt.notification_message)
            return attempt
        destination = self.destination(attempt)
        if not destination:
            attempt.status = "failed"
            attempt.error_code = "invalid_destination"
            attempt.failed_at = now
            attempt.save()
            self.update_message(attempt.notification_message)
            return attempt
        provider = provider_for(attempt.channel)
        attempt.provider = provider.name
        attempt.submitted_at = now
        try:
            body = self.render_payload(attempt)
            title = (
                attempt.notification_message.title_snapshot
                or attempt.notification_message.event_code
            )
            if attempt.channel == "email":
                result = provider.send(destination=destination, subject=title, text=body, html=body)
            elif attempt.channel == "sms":
                result = provider.send(
                    destination=destination,
                    text=body,
                    idempotency_key=attempt.notification_message.idempotency_key,
                )
            else:
                result = provider.send(
                    device_token=destination,
                    title=title,
                    body=body,
                    data={
                        "notification_reference": attempt.notification_message.notification_reference
                    },
                )
            attempt.status = "accepted"
            attempt.provider_accepted_at = timezone.now()
            attempt.provider_message_reference = result.get("provider_message_reference", "")
            attempt.provider_response_metadata_redacted = result.get("metadata", {})
            attempt.error_code = ""
            attempt.safe_error_message = ""
        except Exception as exc:
            attempt.status = "failed"
            attempt.failed_at = timezone.now()
            attempt.error_code = "provider_unavailable"
            attempt.safe_error_message = type(exc).__name__
            attempt.next_retry_at = timezone.now() + timezone.timedelta(
                seconds=self.retry_delay(attempt.attempt_number)
            )
        attempt.save()
        self.update_message(attempt.notification_message)
        return attempt

    def update_message(self, msg):
        states = list(msg.delivery_attempts.values_list("status", flat=True))
        msg.processed_at = timezone.now()
        good = {"delivered", "accepted", "suppressed"}
        bad = {"failed", "expired", "cancelled", "dead_letter"}
        msg.status = (
            "completed"
            if states and all(s in good for s in states)
            else "partially_failed"
            if any(s in good for s in states) and any(s in bad for s in states)
            else "failed"
            if states and all(s in bad for s in states)
            else "processing"
        )
        msg.save(update_fields=("status", "processed_at", "updated_at"))

    def retry_delay(self, attempts):
        return min(3600, (2**attempts) * 30) + secrets.randbelow(15) + 1
