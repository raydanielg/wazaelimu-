from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import (
    AuthSession,
    MFADevice,
    OTPChallenge,
    PasswordResetGrant,
    RecoveryCode,
    RefreshTokenRecord,
    SecurityEvent,
    TrustedDevice,
    User,
)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = (
        "username",
        "email",
        "phone_number",
        "account_status",
        "is_verified",
        "mfa_enabled",
        "is_staff",
        "is_active",
        "created_at",
    )
    list_filter = ("account_status", "is_verified", "mfa_enabled", "is_staff", "is_active")
    search_fields = ("username", "email", "phone_number")
    readonly_fields = (
        "created_at",
        "updated_at",
        "email_verified_at",
        "phone_verified_at",
        "password_changed_at",
        "last_login_at",
        "failed_login_count",
        "locked_until",
    )
    fieldsets = DjangoUserAdmin.fieldsets + (
        (
            "Identity security",
            {
                "fields": (
                    "phone_number",
                    "display_name",
                    "is_verified",
                    "email_verified_at",
                    "phone_verified_at",
                    "account_status",
                    "preferred_auth_method",
                    "mfa_enabled",
                    "mfa_required",
                    "last_login_at",
                    "password_changed_at",
                    "failed_login_count",
                    "locked_until",
                    "token_version",
                )
            },
        ),
    )
    actions = ()

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


class ReadOnlyIdentityAdmin(admin.ModelAdmin):
    actions = ()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OTPChallenge)
class OTPChallengeAdmin(ReadOnlyIdentityAdmin):
    list_display = (
        "id",
        "user",
        "destination_type",
        "purpose",
        "status",
        "attempts",
        "resend_count",
        "expires_at",
        "created_at",
    )
    list_filter = ("destination_type", "purpose", "status")
    search_fields = ("id", "user__email", "user__phone_number", "destination_hash")
    exclude = ("destination_ciphertext", "code_hash")


@admin.register(AuthSession)
class AuthSessionAdmin(ReadOnlyIdentityAdmin):
    list_display = (
        "session_identifier",
        "user",
        "device_name",
        "platform",
        "status",
        "last_activity_at",
        "expires_at",
        "revoked_at",
    )
    list_filter = ("status", "platform", "authentication_method")
    search_fields = ("session_identifier", "user__email", "user__phone_number")


@admin.register(RefreshTokenRecord)
class RefreshTokenRecordAdmin(ReadOnlyIdentityAdmin):
    list_display = (
        "id",
        "user",
        "session",
        "family_id",
        "expires_at",
        "rotated_at",
        "revoked_at",
        "revoked_reason",
    )
    list_filter = ("revoked_reason",)
    search_fields = ("id", "family_id", "user__email")
    exclude = ("token_hash",)


@admin.register(PasswordResetGrant)
class PasswordResetGrantAdmin(ReadOnlyIdentityAdmin):
    list_display = ("id", "user", "expires_at", "used_at", "created_at")
    search_fields = ("id", "user__email")
    exclude = ("grant_hash",)


@admin.register(MFADevice)
class MFADeviceAdmin(ReadOnlyIdentityAdmin):
    list_display = (
        "id",
        "user",
        "name",
        "method",
        "is_enabled",
        "confirmed_at",
        "last_used_at",
        "created_at",
    )
    list_filter = ("method", "is_enabled")
    search_fields = ("id", "user__email", "name")
    exclude = ("encrypted_secret",)


@admin.register(RecoveryCode)
class RecoveryCodeAdmin(ReadOnlyIdentityAdmin):
    list_display = ("id", "user", "device", "used_at", "created_at")
    search_fields = ("id", "user__email")
    exclude = ("code_hash",)


@admin.register(SecurityEvent)
class SecurityEventAdmin(ReadOnlyIdentityAdmin):
    list_display = (
        "id",
        "user",
        "event_type",
        "event_status",
        "severity",
        "source",
        "ip_address",
        "occurred_at",
    )
    list_filter = ("event_type", "event_status", "severity", "source")
    search_fields = ("id", "user__email", "correlation_id")


@admin.register(TrustedDevice)
class TrustedDeviceAdmin(ReadOnlyIdentityAdmin):
    list_display = ("id", "user", "device_name", "expires_at", "last_seen_at", "revoked_at")
    search_fields = ("id", "user__email", "device_name")
    exclude = ("device_fingerprint_hash",)
