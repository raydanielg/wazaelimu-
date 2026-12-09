import logging

from django.conf import settings
from django.utils import timezone

from apps.identity.services.utils import encrypt_value

from .base import NotificationAdapter

logger = logging.getLogger(__name__)


class Module07NotificationAdapter(NotificationAdapter):
    def send_invitation(self, invitation, raw_token, invitation_type):
        user = getattr(invitation, "invited_user", None)
        if not user:
            return {"queued": False, "reason": "recipient_user_unavailable"}
        try:
            from apps.notifications.services.notification_service import NotificationService

            org = getattr(invitation, "organization", None)
            inst = getattr(invitation, "institution", None)
            name = getattr(org or inst, "display_name", None) or getattr(
                org or inst, "name", "Waza Elimu"
            )
            event = (
                "organization.membership.invited"
                if invitation_type == "organization"
                else "institution.membership.invited"
            )
            key = f"{invitation_type}-invitation-{invitation.id}"
            msg = NotificationService().dispatch(
                event,
                user,
                {f"{invitation_type}_name": name, "invitation_url": "/account/invitations"},
                key,
                "organizations",
                str(invitation.id),
            )
            if isinstance(msg, dict):
                return {"queued": False, **msg}
            base = getattr(settings, "FRONTEND_BASE_URL", "").rstrip("/") or "http://localhost:3000"
            protected = f"You have been invited to join {name}. Accept invitation: {base}/invitations/accept?token={raw_token}"
            for attempt in msg.delivery_attempts.filter(channel__in=("email", "sms")):
                attempt.payload_ciphertext = encrypt_value(protected)
                attempt.payload_expires_at = timezone.now() + timezone.timedelta(hours=72)
                attempt.save(
                    update_fields=("payload_ciphertext", "payload_expires_at", "updated_at")
                )
            return {"queued": True, "notification_reference": msg.notification_reference}
        except Exception as exc:
            logger.warning(
                "Invitation notification delivery failed type=%s invitation=%s error=%s",
                invitation_type,
                invitation.id,
                type(exc).__name__,
            )
            return {"queued": False, "reason": "notification_dispatch_failed"}
