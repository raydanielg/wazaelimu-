import secrets

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction

from apps.identity.exceptions import IdentityConflictError, IdentityValidationError
from apps.identity.models import User
from apps.identity.services.policy import identity_policy_configuration
from apps.identity.services.security_event_service import SecurityEventService
from apps.identity.services.verification_service import VerificationService


class RegistrationService:
    def check_identifier_availability(self, email=None, phone_number=None):
        email_taken = bool(email and User.objects.filter(email=email).exists())
        phone_taken = bool(phone_number and User.objects.filter(phone_number=phone_number).exists())
        return not email_taken and not phone_taken

    def validate_registration(self, data):
        email = User.objects.normalize_email_identifier(data.get("email"))
        try:
            phone = (
                User.objects.normalize_phone_identifier(data.get("phone_number"))
                if data.get("phone_number")
                else None
            )
        except DjangoValidationError as exc:
            raise IdentityValidationError(
                "Enter a valid phone number.",
                details=exc.message_dict if hasattr(exc, "message_dict") else {},
            ) from exc
        if not email and not phone:
            raise IdentityValidationError("At least one email or phone identifier is required.")
        policy = identity_policy_configuration("identity.registration")
        if email:
            domain = email.rsplit("@", 1)[-1].lower()
            allowed_domains = {
                str(item).lower() for item in policy.get("allowed_email_domains", [])
            }
            blocked_domains = {
                str(item).lower() for item in policy.get("blocked_email_domains", [])
            }
            if allowed_domains and domain not in allowed_domains:
                raise IdentityValidationError(
                    "This email domain is not eligible for registration.",
                    details={"email": ["Email domain is not allowed."]},
                )
            if domain in blocked_domains:
                raise IdentityValidationError(
                    "This email domain is not eligible for registration.",
                    details={"email": ["Email domain is blocked."]},
                )
        if data.get("password") != data.get("password_confirm"):
            raise IdentityValidationError(
                "Password confirmation does not match.",
                details={"password_confirm": ["Passwords do not match."]},
            )
        try:
            validate_password(data["password"])
        except DjangoValidationError as exc:
            raise IdentityValidationError(
                "Password does not satisfy security requirements.",
                details={"password": exc.messages},
            ) from exc
        return email, phone

    def create_pending_account(self, data, email, phone):
        try:
            with transaction.atomic():
                return User.objects.create_user(
                    username=f"u{secrets.token_hex(8)}",
                    email=email,
                    phone_number=phone,
                    password=data["password"],
                    first_name=data.get("first_name", "")[:150],
                    last_name=data.get("last_name", "")[:150],
                    display_name=data.get("display_name", "")[:160],
                    preferred_auth_method=data.get(
                        "preferred_channel", "email" if email else "phone"
                    ),
                    account_status="pending_verification",
                    is_active=True,
                )
        except IntegrityError as exc:
            raise IdentityConflictError(
                "An account using the supplied identifier already exists."
            ) from exc

    def register_user(self, data, request=None):
        email, phone = self.validate_registration(data)
        events = SecurityEventService()
        events.record_event(
            "registration_started",
            None,
            request,
            metadata={"channel": data.get("preferred_channel", "email")},
        )
        user = self.create_pending_account(data, email, phone)
        channel = data.get("preferred_channel") or ("email" if email else "phone")
        if channel == "email" and not email:
            raise IdentityValidationError(
                "An email address is required for email verification preference.",
                details={"preferred_channel": ["Email is not available for this account."]},
            )
        if channel == "phone" and not phone:
            raise IdentityValidationError(
                "A phone number is required for phone verification preference.",
                details={"preferred_channel": ["Phone is not available for this account."]},
            )
        if channel == "phone":
            purpose, destination = "phone_verification", phone
        else:
            purpose, destination = "email_verification", email
        challenge, dev_code = VerificationService().create_otp(
            destination, channel, purpose, user=user, request=request
        )
        events.record_event("registration_completed", user, request)
        return user, challenge, dev_code
