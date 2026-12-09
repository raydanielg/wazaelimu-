from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.identity.adapters.otp_delivery.console import ConsoleOTPDeliveryAdapter
from apps.identity.adapters.otp_delivery.module07 import Module07OTPDeliveryAdapter
from apps.identity.exceptions import OTPError
from apps.identity.models import OTPChallenge, User
from apps.identity.services.policy import policy_flag, policy_value
from apps.identity.services.security_event_service import SecurityEventService
from apps.identity.services.utils import decrypt_value, encrypt_value, random_code, secret_digest


class VerificationService:
    @property
    def otp_ttl_seconds(self):
        return policy_value(
            "identity.otp", "ttl_seconds", getattr(settings, "IDENTITY_OTP_TTL_SECONDS", 600)
        )

    @property
    def resend_cooldown_seconds(self):
        return policy_value("identity.otp", "resend_cooldown_seconds", 60)

    @property
    def max_resends(self):
        return policy_value("identity.otp", "max_resends", 5)

    def __init__(self):
        self.events = SecurityEventService()

    def _adapter(self, destination_type):
        console_allowed = getattr(settings, "ENVIRONMENT", "development") != "production"
        if console_allowed and getattr(settings, "IDENTITY_OTP_CONSOLE_DELIVERY", settings.DEBUG):
            return ConsoleOTPDeliveryAdapter()
        return Module07OTPDeliveryAdapter()

    def normalize_destination(self, destination, destination_type):
        if destination_type == "email":
            return User.objects.normalize_email_identifier(destination)
        return User.objects.normalize_phone_identifier(destination)

    def create_otp(self, destination, destination_type, purpose, user=None, request=None):
        destination = self.normalize_destination(destination, destination_type)
        destination_hash = secret_digest(f"{destination_type}:{destination}")
        with transaction.atomic():
            OTPChallenge.objects.select_for_update().filter(
                destination_hash=destination_hash, purpose=purpose, status="pending"
            ).update(status="cancelled")
            code = random_code()
            challenge = OTPChallenge.objects.create(
                user=user,
                destination_type=destination_type,
                destination_hash=destination_hash,
                destination_ciphertext=encrypt_value(destination),
                purpose=purpose,
                code_hash=secret_digest(code),
                expires_at=timezone.now() + timedelta(seconds=self.otp_ttl_seconds),
                last_sent_at=timezone.now(),
            )
        self.send_otp(challenge, code, request=request)
        return challenge, code

    def send_otp(self, challenge, code, request=None):
        encrypted_code = encrypt_value(code)
        destination = self.normalize_destination(
            decrypt_value(challenge.destination_ciphertext), challenge.destination_type
        )
        if (
            settings.DEBUG
            and getattr(settings, "ENVIRONMENT", "development") != "production"
            and getattr(settings, "IDENTITY_OTP_CONSOLE_DELIVERY", True)
        ):
            try:
                self._adapter(challenge.destination_type).send(destination, code, challenge.purpose)
                self.events.record_event(
                    "otp_sent",
                    challenge.user,
                    request,
                    metadata={
                        "purpose": challenge.purpose,
                        "destination_type": challenge.destination_type,
                    },
                )
            except Exception as exc:
                challenge.status = "failed"
                challenge.save(update_fields=("status",))
                raise OTPError(
                    "Verification code could not be delivered. Please try again."
                ) from exc
        else:
            from apps.identity.tasks.otp_tasks import (
                send_password_reset_otp_task,
                send_verification_otp_task,
            )

            task = (
                send_password_reset_otp_task
                if challenge.purpose == "password_reset"
                else send_verification_otp_task
            )
            task.delay(str(challenge.id), encrypted_code)
        return True

    def _active_challenge(self, destination, destination_type, purpose):
        destination = self.normalize_destination(destination, destination_type)
        destination_hash = secret_digest(f"{destination_type}:{destination}")
        return (
            OTPChallenge.objects.filter(
                destination_hash=destination_hash,
                destination_type=destination_type,
                purpose=purpose,
                status="pending",
            )
            .order_by("-created_at")
            .first()
        )

    def verify_otp(
        self, destination, destination_type, purpose, code, request=None, expected_user=None
    ):
        failure = None
        verified_challenge = None
        with transaction.atomic():
            challenge = self._active_challenge(destination, destination_type, purpose)
            if challenge is None:
                failure = OTPError("Verification code is invalid or expired.")
            else:
                challenge = OTPChallenge.objects.select_for_update().get(pk=challenge.pk)
                if expected_user is not None and challenge.user_id != expected_user.id:
                    failure = OTPError("Verification code is invalid or expired.")
                elif challenge.expires_at <= timezone.now() or challenge.status != "pending":
                    challenge.status = "expired"
                    challenge.save(update_fields=("status",))
                    failure = OTPError("Verification code is invalid or expired.")
                elif challenge.attempts >= challenge.max_attempts:
                    challenge.status = "failed"
                    challenge.save(update_fields=("status",))
                    failure = OTPError("Verification code is invalid or expired.")
                elif not hmac_compare(challenge.code_hash, secret_digest(str(code).strip())):
                    challenge.attempts += 1
                    challenge.save(update_fields=("attempts",))
                    self.events.record_event(
                        "otp_failed",
                        challenge.user,
                        request,
                        status="failure",
                        severity="warning",
                        metadata={"purpose": purpose},
                    )
                    failure = OTPError("Verification code is invalid or expired.")
                else:
                    challenge.verified_at = timezone.now()
                    challenge.consumed_at = challenge.verified_at
                    challenge.status = "consumed"
                    challenge.save(update_fields=("verified_at", "consumed_at", "status"))
                    user = challenge.user
                    if user:
                        if purpose == "email_verification":
                            user.email_verified_at = timezone.now()
                        if purpose == "phone_verification":
                            user.phone_verified_at = timezone.now()
                        if purpose in ("email_verification", "phone_verification"):
                            if policy_flag("identity.registration", "require_all_contacts", False):
                                has_verified_contact = bool(
                                    (not user.email or user.email_verified_at)
                                    and (not user.phone_number or user.phone_verified_at)
                                )
                            else:
                                has_verified_contact = bool(
                                    (user.email and user.email_verified_at)
                                    or (user.phone_number and user.phone_verified_at)
                                )
                            if has_verified_contact:
                                user.is_verified = True
                                user.account_status = "active"
                        user.save()
                        self.events.record_event(
                            "contact_verified",
                            user,
                            request,
                            metadata={"purpose": purpose, "destination_type": destination_type},
                        )
                    verified_challenge = challenge
        if failure is not None:
            raise failure
        return verified_challenge

    def consume_otp(
        self, destination, destination_type, purpose, code, request=None, expected_user=None
    ):
        return self.verify_otp(
            destination,
            destination_type,
            purpose,
            code,
            request=request,
            expected_user=expected_user,
        )

    def resend_otp(self, destination, destination_type, purpose, user=None, request=None):
        existing = self._active_challenge(destination, destination_type, purpose)
        if (
            existing
            and existing.last_sent_at
            and (timezone.now() - existing.last_sent_at).total_seconds()
            < self.resend_cooldown_seconds
        ):
            raise OTPError("Please wait before requesting another verification code.")
        if existing and existing.resend_count >= self.max_resends:
            raise OTPError("Verification code resend limit reached.")
        challenge, code = self.create_otp(
            destination, destination_type, purpose, user=user, request=request
        )
        if existing:
            challenge.resend_count = existing.resend_count + 1
            challenge.save(update_fields=("resend_count",))
        return challenge, code

    def expire_challenges(self):
        return OTPChallenge.objects.filter(status="pending", expires_at__lt=timezone.now()).update(
            status="expired"
        )


def hmac_compare(left, right):
    import hmac

    return hmac.compare_digest(left, right)
