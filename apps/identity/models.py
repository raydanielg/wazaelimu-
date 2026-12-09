import uuid

import phonenumbers
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from .constants import ACCOUNT_STATUSES, OTP_PURPOSES, SECURITY_EVENT_TYPES, SESSION_STATUSES


def utcnow():
    return timezone.now()


class WazaUserManager(DjangoUserManager):
    def normalize_email_identifier(self, email):
        if not email:
            return None
        return self.normalize_email(email).strip().lower()

    def normalize_phone_identifier(self, phone_number):
        if not phone_number:
            return None
        try:
            parsed = phonenumbers.parse(str(phone_number), "TZ")
        except phonenumbers.NumberParseException as exc:
            raise ValidationError({"phone_number": "Enter a valid phone number."}) from exc
        if not phonenumbers.is_valid_number(parsed):
            raise ValidationError({"phone_number": "Enter a valid phone number."})
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)

    def create_user(
        self, username=None, email=None, password=None, phone_number=None, **extra_fields
    ):
        email = self.normalize_email_identifier(email)
        phone_number = self.normalize_phone_identifier(phone_number) if phone_number else None
        if not email and not phone_number:
            raise ValueError("A user must have at least one email or phone identifier.")
        if not username:
            username = email or phone_number
        user = self.model(username=username, email=email, phone_number=phone_number, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username=None, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("account_status", "active")
        extra_fields.setdefault("is_verified", True)
        return self.create_user(username=username, email=email, password=password, **extra_fields)


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, null=True, blank=True)
    phone_number = models.CharField(max_length=32, unique=True, null=True, blank=True)
    display_name = models.CharField(max_length=160, blank=True)
    is_verified = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    account_status = models.CharField(
        max_length=32, choices=ACCOUNT_STATUSES, default="pending_verification", db_index=True
    )
    preferred_auth_method = models.CharField(
        max_length=20, choices=(("email", "Email"), ("phone", "Phone")), default="email"
    )
    mfa_enabled = models.BooleanField(default=False)
    mfa_required = models.BooleanField(default=False)
    last_login_at = models.DateTimeField(null=True, blank=True)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    failed_login_count = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    token_version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = WazaUserManager()

    class Meta:
        ordering = ("username",)
        indexes = (
            models.Index(fields=("email",)),
            models.Index(fields=("phone_number",)),
            models.Index(fields=("account_status",)),
        )
        constraints = (
            models.UniqueConstraint(Lower("email"), name="identity_user_email_ci_unique"),
            models.CheckConstraint(
                condition=models.Q(email__isnull=False) | models.Q(phone_number__isnull=False),
                name="identity_user_identifier_required",
            ),
        )

    def __str__(self):
        return self.email or self.phone_number or self.username


class IdentityUUIDModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        abstract = True


class OTPChallenge(IdentityUUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="otp_challenges",
    )
    destination_type = models.CharField(
        max_length=10, choices=(("email", "Email"), ("phone", "Phone"))
    )
    destination_hash = models.CharField(max_length=64, db_index=True)
    destination_ciphertext = models.TextField()
    purpose = models.CharField(max_length=40, choices=OTP_PURPOSES, db_index=True)
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField(db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    resend_count = models.PositiveSmallIntegerField(default=0)
    last_sent_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=(
            ("pending", "Pending"),
            ("verified", "Verified"),
            ("consumed", "Consumed"),
            ("expired", "Expired"),
            ("cancelled", "Cancelled"),
            ("failed", "Failed"),
        ),
        default="pending",
        db_index=True,
    )

    class Meta:
        indexes = (
            models.Index(fields=("purpose", "status", "expires_at")),
            models.Index(fields=("user", "purpose", "status")),
        )


class AuthSession(IdentityUUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="auth_sessions"
    )
    session_identifier = models.UUIDField(default=uuid.uuid4, unique=True)
    device_name = models.CharField(max_length=160, blank=True)
    platform = models.CharField(max_length=40, blank=True)
    application_version = models.CharField(max_length=40, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    last_activity_at = models.DateTimeField(default=utcnow)
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revocation_reason = models.CharField(max_length=120, blank=True)
    status = models.CharField(
        max_length=20, choices=SESSION_STATUSES, default="active", db_index=True
    )
    authentication_method = models.CharField(max_length=30, default="password")
    mfa_verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("user", "status", "expires_at")),)


class RefreshTokenRecord(IdentityUUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="refresh_tokens"
    )
    session = models.ForeignKey(
        AuthSession, on_delete=models.CASCADE, related_name="refresh_tokens"
    )
    family_id = models.UUIDField(default=uuid.uuid4, db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_reason = models.CharField(max_length=120, blank=True)
    replaced_by = models.UUIDField(null=True, blank=True)
    rotated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (
            models.Index(fields=("family_id", "revoked_at")),
            models.Index(fields=("session", "revoked_at")),
        )


class PasswordResetGrant(IdentityUUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="password_reset_grants"
    )
    grant_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)


class MFADevice(IdentityUUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mfa_devices"
    )
    name = models.CharField(max_length=120, default="Authenticator")
    method = models.CharField(max_length=20, choices=(("totp", "TOTP"),), default="totp")
    encrypted_secret = models.TextField()
    is_enabled = models.BooleanField(default=False)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("user", "is_enabled")),)


class RecoveryCode(IdentityUUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recovery_codes"
    )
    device = models.ForeignKey(
        MFADevice, null=True, blank=True, on_delete=models.CASCADE, related_name="recovery_codes"
    )
    code_hash = models.CharField(max_length=64, unique=True)
    used_at = models.DateTimeField(null=True, blank=True)


class SecurityEvent(IdentityUUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="security_events",
    )
    event_type = models.CharField(max_length=60, choices=SECURITY_EVENT_TYPES, db_index=True)
    event_status = models.CharField(max_length=20, default="success")
    severity = models.CharField(max_length=20, default="info")
    source = models.CharField(max_length=80, default="api")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    session = models.ForeignKey(
        AuthSession,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="security_events",
    )
    correlation_id = models.CharField(max_length=100, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-occurred_at",)
        indexes = (models.Index(fields=("user", "event_type", "occurred_at")),)


class TrustedDevice(IdentityUUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="trusted_devices"
    )
    device_name = models.CharField(max_length=160)
    device_fingerprint_hash = models.CharField(max_length=64, db_index=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
