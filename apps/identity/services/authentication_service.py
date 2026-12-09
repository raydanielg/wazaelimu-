import uuid
from datetime import timedelta

from django.utils import timezone

from apps.identity.exceptions import AccountStateError, InvalidCredentialsError
from apps.identity.models import User
from apps.identity.services.policy import policy_value
from apps.identity.services.security_event_service import SecurityEventService
from apps.identity.services.session_service import SessionService
from apps.identity.services.token_service import TokenService


class AuthenticationService:
    @property
    def max_failed_logins(self):
        return policy_value("identity.authentication", "max_failed_logins", 5)

    @property
    def lock_minutes(self):
        return policy_value("identity.authentication", "lock_minutes", 15)

    def find_user(self, identifier):
        identifier = (identifier or "").strip()
        email = User.objects.normalize_email_identifier(identifier) if "@" in identifier else None
        phone = None
        if not email:
            try:
                phone = User.objects.normalize_phone_identifier(identifier)
            except Exception:
                phone = None
        return (
            User.objects.filter(email=email).first()
            if email
            else User.objects.filter(phone_number=phone).first()
            if phone
            else None
        )

    def validate_account_status(self, user):
        now = timezone.now()
        if user.locked_until and user.locked_until > now:
            raise AccountStateError("This account is temporarily locked. Please try again later.")
        if user.account_status in ("suspended", "closed"):
            raise InvalidCredentialsError()
        if user.account_status == "deactivated":
            raise InvalidCredentialsError()
        if not user.is_active:
            raise InvalidCredentialsError()

    def record_failed_login(self, user, request=None):
        user.failed_login_count += 1
        if user.failed_login_count >= self.max_failed_logins:
            escalation_step = min(max(user.failed_login_count - self.max_failed_logins, 0), 7)
            lock_minutes = self.lock_minutes * (2**escalation_step)
            user.locked_until = timezone.now() + timedelta(minutes=lock_minutes)
            user.account_status = "temporarily_locked"
            SecurityEventService().record_event(
                "account_locked",
                user,
                request,
                severity="high",
                metadata={"lock_minutes": lock_minutes},
            )
        user.save(update_fields=("failed_login_count", "locked_until", "account_status"))
        SecurityEventService().record_login_failure(user, request)

    def reset_failed_login(self, user):
        if (
            user.failed_login_count
            or user.locked_until
            or user.account_status == "temporarily_locked"
        ):
            user.failed_login_count = 0
            user.locked_until = None
            if user.account_status == "temporarily_locked":
                user.account_status = "active" if user.is_verified else "pending_verification"
            user.save(update_fields=("failed_login_count", "locked_until", "account_status"))

    def check_login_risk(self, user, device=None, request=None):
        if request is None:
            return {"risk_signals": []}
        from apps.identity.models import SecurityEvent

        ip_address = request.META.get("REMOTE_ADDR")
        risk_signals = []
        if ip_address:
            successful_logins = SecurityEvent.objects.filter(user=user, event_type="login_success")
            if (
                successful_logins.exclude(ip_address=ip_address).exists()
                and not successful_logins.filter(ip_address=ip_address).exists()
            ):
                risk_signals.append("new_ip_address")
        if user.failed_login_count >= max(2, self.max_failed_logins - 2):
            risk_signals.append("recent_failed_logins")
        if risk_signals:
            SecurityEventService().record_suspicious_activity(
                user, request, {"risk_signals": risk_signals}
            )
        return {"risk_signals": risk_signals}

    def authenticate_user(self, identifier, password, device=None, request=None):
        user = self.find_user(identifier)
        if user is None:
            SecurityEventService().record_login_failure(
                None, request, {"identifier_type": "email" if "@" in identifier else "phone"}
            )
            raise InvalidCredentialsError()
        try:
            self.validate_account_status(user)
        except InvalidCredentialsError:
            raise
        if not user.check_password(password):
            self.record_failed_login(user, request)
            raise InvalidCredentialsError()
        if not user.is_verified or user.account_status != "active":
            SecurityEventService().record_login_failure(
                user, request, {"reason": "verification_required"}
            )
            raise InvalidCredentialsError(
                "Account verification is required before signing in.",
                code="ACCOUNT_VERIFICATION_REQUIRED",
                status_code=403,
            )
        self.check_login_risk(user, device, request)
        self.reset_failed_login(user)
        if user.mfa_enabled or user.mfa_required:
            now = timezone.now()
            challenge = TokenService().encode_limited_token(
                {
                    "sub": str(user.id),
                    "type": "mfa_challenge",
                    "jti": str(uuid.uuid4()),
                    "iat": int(now.timestamp()),
                    "exp": int((now + timedelta(minutes=5)).timestamp()),
                }
            )
            return {"mfa_required": True, "challenge_token": challenge, "expires_in": 300}
        return self.complete_authentication(user, device, request)

    def complete_authentication(self, user, device=None, request=None, mfa_verified=False):
        session = SessionService().create_session(
            user, device, request, mfa_verified_at=timezone.now() if mfa_verified else None
        )
        pair, _ = TokenService().issue_token_pair(user, session, mfa=mfa_verified)
        user.last_login = timezone.now()
        user.last_login_at = user.last_login
        user.save(update_fields=("last_login", "last_login_at"))
        SecurityEventService().record_login_success(user, request, session)
        return {
            "mfa_required": False,
            "tokens": pair,
            "user": {
                "id": str(user.id),
                "email": user.email,
                "phone_number": user.phone_number,
                "is_verified": user.is_verified,
                "mfa_enabled": user.mfa_enabled,
            },
        }
