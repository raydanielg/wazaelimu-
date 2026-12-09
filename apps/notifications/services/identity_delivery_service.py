from django.utils import timezone

from apps.identity.services.utils import encrypt_value
from apps.notifications.exceptions import NotificationValidationError
from apps.notifications.services.notification_service import NotificationService


class IdentityDeliveryService:
    EVENTS = {
        "otp": "account.verification.required",
        "password_reset": "account.password.reset",
        "mfa": "account.security.login_alert",
    }

    def deliver(
        self, user, purpose, channel, protected_payload, expires_at, source_module="identity"
    ):
        if purpose not in self.EVENTS:
            raise NotificationValidationError("Unsupported identity delivery purpose.")
        if channel not in {"email", "sms"}:
            raise NotificationValidationError("Identity delivery supports only email and SMS.")
        if not protected_payload:
            raise NotificationValidationError("Protected identity payload is required.")
        msg = NotificationService().dispatch(
            self.EVENTS[purpose],
            user,
            {"display_name": user.display_name or user.username},
            f"identity-{purpose}-{user.id}-{timezone.now().timestamp()}",
            source_module,
            allow_unverified_contact=True,
            channel_override=channel,
        )
        if isinstance(msg, dict):
            return msg
        att = msg.delivery_attempts.filter(channel=channel).first()
        if att:
            att.payload_ciphertext = encrypt_value(protected_payload)
            att.payload_expires_at = expires_at
            att.save(update_fields=("payload_ciphertext", "payload_expires_at", "updated_at"))
        return msg
