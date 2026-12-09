import secrets

import pyotp
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.identity.exceptions import MFAError, TokenError
from apps.identity.models import MFADevice, RecoveryCode, User
from apps.identity.services.security_event_service import SecurityEventService
from apps.identity.services.token_service import TokenService
from apps.identity.services.utils import decrypt_value, encrypt_value, secret_digest


class MFAService:
    recovery_code_count = 10

    def setup_totp(self, user, device_name="Authenticator"):
        MFADevice.objects.filter(user=user, is_enabled=False).delete()
        secret = pyotp.random_base32()
        device = MFADevice.objects.create(
            user=user,
            name=device_name[:120],
            encrypted_secret=encrypt_value(secret),
            is_enabled=False,
        )
        uri = pyotp.totp.TOTP(secret).provisioning_uri(
            name=user.email or user.phone_number or user.username, issuer_name="Waza Elimu"
        )
        return device, uri

    def confirm_totp(self, user, device_id, code, request=None):
        device = MFADevice.objects.filter(user=user, pk=device_id, is_enabled=False).first()
        if not device:
            raise MFAError("MFA enrollment was not found.")
        if not pyotp.TOTP(decrypt_value(device.encrypted_secret)).verify(
            str(code).strip(), valid_window=1
        ):
            SecurityEventService().record_event(
                "mfa_failed", user, request, status="failure", severity="warning"
            )
            raise MFAError("The authenticator code is invalid.")
        with transaction.atomic():
            device.is_enabled = True
            device.confirmed_at = timezone.now()
            device.save(update_fields=("is_enabled", "confirmed_at"))
            user.mfa_enabled = True
            user.save(update_fields=("mfa_enabled",))
            codes = self.generate_recovery_codes(user, device)
        SecurityEventService().record_event("mfa_enabled", user, request)
        return device, codes

    def active_device(self, user):
        return (
            MFADevice.objects.filter(user=user, is_enabled=True).order_by("-confirmed_at").first()
        )

    def verify_totp(self, user, code, request=None):
        device = self.active_device(user)
        if not device:
            raise MFAError("MFA is not enabled for this account.")
        if pyotp.TOTP(decrypt_value(device.encrypted_secret)).verify(
            str(code).strip(), valid_window=1
        ):
            device.last_used_at = timezone.now()
            device.save(update_fields=("last_used_at",))
            return True
        SecurityEventService().record_event(
            "mfa_failed", user, request, status="failure", severity="warning"
        )
        raise MFAError("The authentication code is invalid.")

    def generate_recovery_codes(self, user, device=None):
        device = device or self.active_device(user)
        RecoveryCode.objects.filter(user=user, used_at__isnull=True).delete()
        plaintext = [
            f"{secrets.token_hex(4)}-{secrets.token_hex(4)}"
            for _ in range(self.recovery_code_count)
        ]
        RecoveryCode.objects.bulk_create(
            [
                RecoveryCode(user=user, device=device, code_hash=secret_digest(code))
                for code in plaintext
            ]
        )
        return plaintext

    def consume_recovery_code(self, user, code, request=None):
        digest = secret_digest(str(code).strip())
        with transaction.atomic():
            recovery = (
                RecoveryCode.objects.select_for_update()
                .filter(user=user, code_hash=digest, used_at__isnull=True)
                .first()
            )
            if not recovery:
                SecurityEventService().record_event(
                    "mfa_failed",
                    user,
                    request,
                    status="failure",
                    severity="warning",
                    metadata={"method": "recovery_code"},
                )
                raise MFAError("The recovery code is invalid.")
            recovery.used_at = timezone.now()
            recovery.save(update_fields=("used_at",))
        SecurityEventService().record_event("recovery_code_used", user, request)
        return True

    def verify_any(self, user, code, method="totp", request=None):
        if method == "recovery_code":
            return self.consume_recovery_code(user, code, request)
        return self.verify_totp(user, code, request)

    def complete_login(self, challenge_token, code, method, device=None, request=None):
        claims = TokenService().decode_token(challenge_token, expected_type="mfa_challenge")
        challenge_key = f"identity-mfa-challenge:{secret_digest(challenge_token)}"
        if not cache.add(challenge_key, "consumed", timeout=300):
            raise TokenError("MFA challenge has already been used or is invalid.")
        user = User.objects.filter(pk=claims["sub"]).first()
        if not user:
            raise TokenError("MFA challenge is invalid or expired.")
        try:
            self.verify_any(user, code, method, request)
        except Exception:
            cache.delete(challenge_key)
            raise
        from apps.identity.services.authentication_service import AuthenticationService

        return AuthenticationService().complete_authentication(
            user, device, request, mfa_verified=True
        )

    def disable_mfa(self, user, code, method="totp", request=None):
        if user.mfa_required:
            raise MFAError(
                "MFA is required for this account and cannot be disabled through self-service."
            )
        self.verify_any(user, code, method, request)
        with transaction.atomic():
            MFADevice.objects.filter(user=user).update(is_enabled=False)
            RecoveryCode.objects.filter(user=user, used_at__isnull=True).delete()
            user.mfa_enabled = False
            user.save(update_fields=("mfa_enabled",))
        SecurityEventService().record_event("mfa_disabled", user, request)
        return True

    def require_step_up_authentication(self, user, code, method="totp", request=None):
        return self.verify_any(user, code, method, request)
