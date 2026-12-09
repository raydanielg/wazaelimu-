from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.identity.exceptions import SessionError
from apps.identity.models import AuthSession
from apps.identity.services.policy import policy_value
from apps.identity.services.security_event_service import SecurityEventService


class SessionService:
    @property
    def session_days(self):
        return policy_value("identity.sessions", "session_days", 7)

    def create_session(
        self,
        user,
        device=None,
        request=None,
        authentication_method="password",
        mfa_verified_at=None,
    ):
        device = device or {}
        return AuthSession.objects.create(
            user=user,
            device_name=device.get("name", "")[:160],
            platform=device.get("platform", "")[:40],
            application_version=device.get("app_version", "")[:40],
            ip_address=request.META.get("REMOTE_ADDR") if request else None,
            user_agent=(request.META.get("HTTP_USER_AGENT", "") if request else "")[:300],
            expires_at=timezone.now() + timedelta(days=self.session_days),
            authentication_method=authentication_method,
            mfa_verified_at=mfa_verified_at,
        )

    def list_user_sessions(self, user):
        return AuthSession.objects.filter(user=user).order_by("-last_activity_at")

    def validate_active_session(self, session_id):
        session = (
            AuthSession.objects.filter(
                session_identifier=session_id, status="active", expires_at__gt=timezone.now()
            )
            .select_related("user")
            .first()
        )
        if not session:
            raise SessionError("Session is expired or revoked.")
        session.last_activity_at = timezone.now()
        session.save(update_fields=("last_activity_at",))
        return session

    def revoke_session(self, session, actor=None, reason="user_revoked"):
        with transaction.atomic():
            session = AuthSession.objects.select_for_update().get(pk=session.pk)
            if session.status == "active":
                session.status = "revoked"
                session.revoked_at = timezone.now()
                session.revocation_reason = reason
                session.save(update_fields=("status", "revoked_at", "revocation_reason"))
                session.refresh_tokens.filter(revoked_at__isnull=True).update(
                    revoked_at=timezone.now(), revoked_reason=reason
                )
                SecurityEventService().record_event(
                    "session_revoked", session.user, session=session, metadata={"reason": reason}
                )
        return session

    def revoke_other_sessions(self, user, current_session):
        count = 0
        for session in AuthSession.objects.filter(user=user, status="active").exclude(
            pk=current_session.pk
        ):
            self.revoke_session(session, user, "revoke_others")
            count += 1
        return count

    def revoke_all_sessions(self, user, reason="revoke_all"):
        count = 0
        for session in AuthSession.objects.filter(user=user, status="active"):
            self.revoke_session(session, user, reason)
            count += 1
        user.token_version += 1
        user.save(update_fields=("token_version",))
        return count

    def expire_sessions(self):
        return AuthSession.objects.filter(status="active", expires_at__lt=timezone.now()).update(
            status="expired"
        )
