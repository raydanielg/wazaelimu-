import secrets
from datetime import timedelta

from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone

from apps.identity.exceptions import InvalidCredentialsError, TokenError
from apps.identity.models import PasswordResetGrant
from apps.identity.services.security_event_service import SecurityEventService
from apps.identity.services.session_service import SessionService
from apps.identity.services.utils import secret_digest
from apps.identity.services.verification_service import VerificationService


class PasswordService:
    def validate_password(self, user, password):
        validate_password(password, user=user)

    def change_password(self, user, current_password, new_password, request=None):
        if not user.check_password(current_password):
            raise InvalidCredentialsError("Current password is incorrect.")
        self.validate_password(user, new_password)
        with transaction.atomic():
            user.set_password(new_password)
            user.password_changed_at = timezone.now()
            user.token_version += 1
            user.save(update_fields=("password", "password_changed_at", "token_version"))
            current_session = getattr(request, "auth_session", None) if request else None
            if current_session:
                SessionService().revoke_other_sessions(user, current_session)
        SecurityEventService().record_event("password_changed", user, request)
        return user

    def request_password_reset(self, user, destination, destination_type, request=None):
        challenge, dev_code = VerificationService().create_otp(
            destination, destination_type, "password_reset", user=user, request=request
        )
        SecurityEventService().record_event("password_reset_requested", user, request)
        return challenge, dev_code

    def verify_reset_challenge(self, destination, destination_type, code, request=None):
        return VerificationService().verify_otp(
            destination, destination_type, "password_reset", code, request
        )

    def create_reset_grant(self, user):
        PasswordResetGrant.objects.filter(user=user, used_at__isnull=True).update(
            used_at=timezone.now()
        )
        raw = secrets.token_urlsafe(40)
        grant = PasswordResetGrant.objects.create(
            user=user,
            grant_hash=secret_digest(raw),
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        return raw, grant

    def confirm_password_reset(self, user, raw_grant, new_password, request=None):
        self.validate_password(user, new_password)
        with transaction.atomic():
            grant = (
                PasswordResetGrant.objects.select_for_update()
                .filter(user=user, grant_hash=secret_digest(raw_grant), used_at__isnull=True)
                .first()
            )
            if not grant or grant.expires_at <= timezone.now():
                raise TokenError("Password reset grant is invalid or expired.")
            grant.used_at = timezone.now()
            grant.save(update_fields=("used_at",))
            user.set_password(new_password)
            user.password_changed_at = timezone.now()
            user.token_version += 1
            user.save(update_fields=("password", "password_changed_at", "token_version"))
            SessionService().revoke_all_sessions(user, "password_reset")
        SecurityEventService().record_event("password_reset_completed", user, request)
        return user
