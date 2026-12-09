from rest_framework import serializers

from apps.identity.models import AuthSession, SecurityEvent


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False, allow_null=True)
    phone_number = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    preferred_channel = serializers.ChoiceField(choices=("email", "phone"), required=False)


class OTPVerifySerializer(serializers.Serializer):
    destination = serializers.CharField()
    destination_type = serializers.ChoiceField(choices=("email", "phone"))
    purpose = serializers.ChoiceField(
        choices=(
            "email_verification",
            "phone_verification",
            "password_reset",
            "email_change",
            "phone_change",
            "login_verification",
        )
    )
    code = serializers.CharField(min_length=4, max_length=12)


class ResendOTPSerializer(serializers.Serializer):
    destination = serializers.CharField()
    destination_type = serializers.ChoiceField(choices=("email", "phone"))
    purpose = serializers.ChoiceField(
        choices=(
            "email_verification",
            "phone_verification",
            "password_reset",
            "email_change",
            "phone_change",
            "login_verification",
        )
    )


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    device = serializers.DictField(required=False, default=dict)


class RefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError({"new_password_confirm": "Passwords do not match."})
        return attrs


class PasswordResetRequestSerializer(serializers.Serializer):
    identifier = serializers.CharField()


class PasswordResetVerifySerializer(serializers.Serializer):
    destination = serializers.CharField()
    destination_type = serializers.ChoiceField(choices=("email", "phone"))
    code = serializers.CharField(min_length=4, max_length=12)


class PasswordResetConfirmSerializer(serializers.Serializer):
    identifier = serializers.CharField()
    grant = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError({"new_password_confirm": "Passwords do not match."})
        return attrs


class MFASetupSerializer(serializers.Serializer):
    device_name = serializers.CharField(required=False, default="Authenticator", max_length=120)


class MFAConfirmSerializer(serializers.Serializer):
    device_id = serializers.UUIDField()
    code = serializers.CharField(min_length=6, max_length=10)


class MFAVerifySerializer(serializers.Serializer):
    code = serializers.CharField(min_length=4, max_length=32)
    method = serializers.ChoiceField(choices=("totp", "recovery_code"), default="totp")


class MFACompleteLoginSerializer(MFAVerifySerializer):
    challenge_token = serializers.CharField()
    device = serializers.DictField(required=False, default=dict)


class ContactChangeSerializer(serializers.Serializer):
    value = serializers.CharField()
    code = serializers.CharField(required=False, allow_blank=True)


class ReactivateAccountSerializer(serializers.Serializer):
    identifier = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    code = serializers.CharField(required=False, allow_blank=True, min_length=4, max_length=12)


class AuthSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuthSession
        fields = (
            "id",
            "session_identifier",
            "device_name",
            "platform",
            "application_version",
            "ip_address",
            "last_activity_at",
            "expires_at",
            "status",
            "authentication_method",
            "mfa_verified_at",
            "created_at",
        )
        read_only_fields = fields


class SecurityEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = SecurityEvent
        fields = (
            "id",
            "event_type",
            "event_status",
            "severity",
            "source",
            "ip_address",
            "correlation_id",
            "safe_metadata",
            "occurred_at",
        )
        read_only_fields = fields


class EmptySerializer(serializers.Serializer):
    pass
