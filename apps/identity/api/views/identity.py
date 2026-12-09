from django.conf import settings
from django.db import transaction
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.core.services.feature_flag_service import FeatureFlagService
from apps.identity.api.serializers import (
    AuthSessionSerializer,
    ContactChangeSerializer,
    EmptySerializer,
    LoginSerializer,
    MFACompleteLoginSerializer,
    MFAConfirmSerializer,
    MFASetupSerializer,
    MFAVerifySerializer,
    OTPVerifySerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    PasswordResetVerifySerializer,
    ReactivateAccountSerializer,
    RefreshSerializer,
    RegisterSerializer,
    ResendOTPSerializer,
    SecurityEventSerializer,
)
from apps.identity.exceptions import AccountStateError, IdentityNotFoundError, SessionError
from apps.identity.models import AuthSession
from apps.identity.permissions.identity_permissions import require_recent_authentication
from apps.identity.services.account_service import AccountService
from apps.identity.services.authentication_service import AuthenticationService
from apps.identity.services.mfa_service import MFAService
from apps.identity.services.password_service import PasswordService
from apps.identity.services.registration_service import RegistrationService
from apps.identity.services.security_event_service import SecurityEventService
from apps.identity.services.session_service import SessionService
from apps.identity.services.token_service import TokenService
from apps.identity.services.utils import enforce_rate_limit
from apps.identity.services.verification_service import VerificationService


def dev_otp_payload(code):
    return (
        {"development_otp": code}
        if getattr(settings, "IDENTITY_EXPOSE_DEVELOPMENT_OTP", settings.DEBUG)
        else {}
    )


def paginate(request, queryset, serializer_class):
    paginator = StandardResultsPagination()
    page = paginator.paginate_queryset(queryset, request)
    serializer = serializer_class(page, many=True)
    return paginator.get_paginated_response(serializer.data)


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Registration"])
class RegisterView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = RegisterSerializer

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = (
            serializer.validated_data.get("email")
            or serializer.validated_data.get("phone_number")
            or "unknown"
        )
        if not FeatureFlagService().evaluate_flag("identity.registration_enabled", default=True):
            raise AccountStateError(
                "Registration is temporarily unavailable.",
                code="REGISTRATION_DISABLED",
                status_code=403,
            )
        enforce_rate_limit("register", f"{identifier}:{request.META.get('REMOTE_ADDR')}", 8, 3600)
        user, challenge, dev_code = RegistrationService().register_user(
            serializer.validated_data, request
        )
        data = {
            "user_id": str(user.id),
            "account_status": user.account_status,
            "verification_required": True,
            "challenge_id": str(challenge.id),
            "expires_at": challenge.expires_at.isoformat(),
        }
        data.update(dev_otp_payload(dev_code))
        return success_response(
            data,
            message="Registration started. Verify the submitted contact identifier.",
            status_code=status.HTTP_201_CREATED,
            request=request,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Contact Verification"])
class VerifyContactView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = OTPVerifySerializer

    def post(self, request):
        serializer = OTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        enforce_rate_limit("otp-verify", data["destination"], 10, 600)
        challenge = VerificationService().verify_otp(
            data["destination"], data["destination_type"], data["purpose"], data["code"], request
        )
        user = challenge.user
        return success_response(
            {
                "verified": True,
                "account_status": user.account_status if user else None,
                "purpose": challenge.purpose,
            },
            message="Contact verified successfully.",
            request=request,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Contact Verification"])
class ResendOTPView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = ResendOTPSerializer

    def post(self, request):
        serializer = ResendOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        enforce_rate_limit(
            "otp-resend", f"{data['destination']}:{request.META.get('REMOTE_ADDR')}", 5, 3600
        )
        from apps.identity.models import User

        verification = VerificationService()
        normalized = verification.normalize_destination(
            data["destination"], data["destination_type"]
        )
        lookup = (
            {"email": normalized}
            if data["destination_type"] == "email"
            else {"phone_number": normalized}
        )
        user = User.objects.filter(**lookup).first()
        challenge, dev_code = verification.resend_otp(
            normalized, data["destination_type"], data["purpose"], user=user, request=request
        )
        payload = {
            "sent": True,
            "challenge_id": str(challenge.id),
            "expires_at": challenge.expires_at.isoformat(),
        }
        payload.update(dev_otp_payload(dev_code))
        return success_response(
            payload,
            message="If the destination is eligible, a verification code has been sent.",
            status_code=status.HTTP_201_CREATED,
            request=request,
        )


class VerifyEmailView(VerifyContactView):
    def post(self, request):
        request.data["destination_type"] = "email"
        request.data["purpose"] = "email_verification"
        return super().post(request)


class VerifyPhoneView(VerifyContactView):
    def post(self, request):
        request.data["destination_type"] = "phone"
        request.data["purpose"] = "phone_verification"
        return super().post(request)


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Authentication"])
class LoginView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = LoginSerializer

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data["identifier"]
        if not FeatureFlagService().evaluate_flag("identity.login_enabled", default=True):
            raise AccountStateError(
                "Authentication is temporarily unavailable.", code="LOGIN_DISABLED", status_code=403
            )
        enforce_rate_limit("login", f"{identifier}:{request.META.get('REMOTE_ADDR')}", 10, 600)
        result = AuthenticationService().authenticate_user(
            identifier,
            serializer.validated_data["password"],
            serializer.validated_data.get("device"),
            request,
        )
        return success_response(
            result,
            message="Authentication successful."
            if not result.get("mfa_required")
            else "Multi-factor authentication is required.",
            request=request,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Authentication"])
class MFACompleteLoginView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = MFACompleteLoginSerializer

    def post(self, request):
        serializer = MFACompleteLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        enforce_rate_limit("mfa-login", data["challenge_token"][-24:], 8, 600)
        result = MFAService().complete_login(
            data["challenge_token"], data["code"], data["method"], data.get("device"), request
        )
        return success_response(result, message="Authentication successful.", request=request)


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Token Management"])
class RefreshTokenView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = RefreshSerializer

    def post(self, request):
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        enforce_rate_limit("refresh", request.META.get("REMOTE_ADDR", "unknown"), 60, 600)
        pair, user, session = TokenService().rotate_refresh_token(
            serializer.validated_data["refresh"], request
        )
        return success_response(
            {"tokens": pair}, message="Token refreshed successfully.", request=request
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Authentication"])
class LogoutView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = EmptySerializer

    def post(self, request):
        session = getattr(request, "auth_session", None)
        if session:
            SessionService().revoke_session(session, request.user, "logout")
            SecurityEventService().record_event("logout", request.user, request, session)
        return success_response(
            None,
            message="Logged out successfully.",
            status_code=status.HTTP_204_NO_CONTENT,
            request=request,
        )


class LogoutAllView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = EmptySerializer

    def post(self, request):
        count = SessionService().revoke_all_sessions(request.user, "logout_all")
        SecurityEventService().record_event(
            "logout", request.user, request, metadata={"all_sessions": True, "count": count}
        )
        return success_response(
            {"revoked_sessions": count}, message="All sessions revoked.", request=request
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Password Security"])
class PasswordChangeView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = PasswordChangeSerializer

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        PasswordService().change_password(
            request.user,
            serializer.validated_data["current_password"],
            serializer.validated_data["new_password"],
            request,
        )
        return success_response(
            {"changed": True}, message="Password changed successfully.", request=request
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Password Security"])
class PasswordResetRequestView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = PasswordResetRequestSerializer

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data["identifier"]
        enforce_rate_limit(
            "password-reset", f"{identifier}:{request.META.get('REMOTE_ADDR')}", 5, 3600
        )
        user = AuthenticationService().find_user(identifier)
        payload = {"accepted": True}
        if user:
            destination_type = "email" if user.email and "@" in identifier else "phone"
            destination = user.email if destination_type == "email" else user.phone_number
            challenge, dev_code = PasswordService().request_password_reset(
                user, destination, destination_type, request
            )
            payload.update(
                {"challenge_id": str(challenge.id), "expires_at": challenge.expires_at.isoformat()}
            )
            payload.update(dev_otp_payload(dev_code))
        return success_response(
            payload,
            message="If the identifier is eligible, password reset instructions have been sent.",
            status_code=status.HTTP_201_CREATED,
            request=request,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Password Security"])
class PasswordResetVerifyView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = PasswordResetVerifySerializer

    def post(self, request):
        serializer = PasswordResetVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            challenge = VerificationService().verify_otp(
                data["destination"],
                data["destination_type"],
                "password_reset",
                data["code"],
                request,
            )
            grant, _record = PasswordService().create_reset_grant(challenge.user)
        return success_response(
            {"reset_grant": grant, "expires_in": 600},
            message="Password reset verification successful.",
            request=request,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Password Security"])
class PasswordResetConfirmView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = PasswordResetConfirmSerializer

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = AuthenticationService().find_user(data["identifier"])
        if not user:
            raise IdentityNotFoundError("Password reset grant is invalid or expired.")
        PasswordService().confirm_password_reset(user, data["grant"], data["new_password"], request)
        return success_response(
            {"reset": True}, message="Password reset successfully.", request=request
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Session Management"])
class SessionListView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        return paginate(
            request, SessionService().list_user_sessions(request.user), AuthSessionSerializer
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Session Management"])
class CurrentSessionView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        session = getattr(request, "auth_session", None)
        if not session:
            raise SessionError("Current session was not found.")
        return success_response(AuthSessionSerializer(session).data, request=request)


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Session Management"])
class SessionDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    def delete(self, request, session_id):
        session = AuthSession.objects.filter(
            session_identifier=session_id, user=request.user
        ).first()
        if not session:
            raise IdentityNotFoundError("Session not found.")
        SessionService().revoke_session(session, request.user, "user_revoked")
        return success_response({"revoked": True}, message="Session revoked.", request=request)


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Session Management"])
class RevokeOtherSessionsView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = EmptySerializer

    def post(self, request):
        count = SessionService().revoke_other_sessions(request.user, request.auth_session)
        return success_response(
            {"revoked_sessions": count}, message="Other sessions revoked.", request=request
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Session Management"])
class RevokeAllSessionsView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = EmptySerializer

    def post(self, request):
        count = SessionService().revoke_all_sessions(request.user, "user_revoke_all")
        return success_response(
            {"revoked_sessions": count}, message="All sessions revoked.", request=request
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Multi-Factor Authentication"])
class MFAStatusView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        device = MFAService().active_device(request.user)
        return success_response(
            {
                "mfa_enabled": request.user.mfa_enabled,
                "mfa_required": request.user.mfa_required,
                "device": {
                    "id": str(device.id),
                    "name": device.name,
                    "confirmed_at": device.confirmed_at.isoformat()
                    if device.confirmed_at
                    else None,
                    "last_used_at": device.last_used_at.isoformat()
                    if device.last_used_at
                    else None,
                }
                if device
                else None,
                "recovery_codes_remaining": request.user.recovery_codes.filter(
                    used_at__isnull=True
                ).count(),
            },
            request=request,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Multi-Factor Authentication"])
class MFASetupView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = MFASetupSerializer

    def post(self, request):
        serializer = MFASetupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        require_recent_authentication(request)
        device, uri = MFAService().setup_totp(
            request.user, serializer.validated_data["device_name"]
        )
        return success_response(
            {"device_id": str(device.id), "provisioning_uri": uri, "otpauth_type": "totp"},
            message="MFA enrollment started.",
            status_code=status.HTTP_201_CREATED,
            request=request,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Multi-Factor Authentication"])
class MFAConfirmView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = MFAConfirmSerializer

    def post(self, request):
        serializer = MFAConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        require_recent_authentication(request)
        device, recovery_codes = MFAService().confirm_totp(
            request.user,
            serializer.validated_data["device_id"],
            serializer.validated_data["code"],
            request,
        )
        return success_response(
            {"device_id": str(device.id), "mfa_enabled": True, "recovery_codes": recovery_codes},
            message="MFA enabled. Store recovery codes securely; they are shown once.",
            request=request,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Multi-Factor Authentication"])
class MFAVerifyView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = MFAVerifySerializer

    def post(self, request):
        serializer = MFAVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        enforce_rate_limit("mfa-verify", str(request.user.id), 8, 600)
        MFAService().verify_any(
            request.user,
            serializer.validated_data["code"],
            serializer.validated_data["method"],
            request,
        )
        return success_response(
            {"verified": True}, message="MFA verification successful.", request=request
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Multi-Factor Authentication"])
class MFADisableView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = MFAVerifySerializer

    def post(self, request):
        serializer = MFAVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        require_recent_authentication(request)
        enforce_rate_limit("mfa-disable", str(request.user.id), 5, 600)
        MFAService().disable_mfa(
            request.user,
            serializer.validated_data["code"],
            serializer.validated_data["method"],
            request,
        )
        return success_response({"mfa_enabled": False}, message="MFA disabled.", request=request)


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Multi-Factor Authentication"])
class RecoveryCodesRegenerateView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = MFAVerifySerializer

    def post(self, request):
        serializer = MFAVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        require_recent_authentication(request)
        MFAService().verify_any(
            request.user,
            serializer.validated_data["code"],
            serializer.validated_data["method"],
            request,
        )
        codes = MFAService().generate_recovery_codes(request.user)
        return success_response(
            {"recovery_codes": codes},
            message="Recovery codes regenerated. Store them securely; they are shown once.",
            request=request,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Account Management"])
class MeView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        user = request.user
        return success_response(
            {
                "id": str(user.id),
                "email": user.email,
                "phone_number": user.phone_number,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "display_name": user.display_name,
                "is_verified": user.is_verified,
                "account_status": user.account_status,
                "email_verified_at": user.email_verified_at.isoformat()
                if user.email_verified_at
                else None,
                "phone_verified_at": user.phone_verified_at.isoformat()
                if user.phone_verified_at
                else None,
                "mfa_enabled": user.mfa_enabled,
                "mfa_required": user.mfa_required,
                "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
                "password_changed_at": user.password_changed_at.isoformat()
                if user.password_changed_at
                else None,
            },
            request=request,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Identity Security"])
class SecuritySummaryView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        user = request.user
        active_sessions = user.auth_sessions.filter(
            status="active", expires_at__gt=timezone.now()
        ).count()
        return success_response(
            {
                "account_status": user.account_status,
                "failed_login_count": user.failed_login_count,
                "locked_until": user.locked_until.isoformat() if user.locked_until else None,
                "active_sessions": active_sessions,
                "mfa_enabled": user.mfa_enabled,
                "recent_security_events": SecurityEventSerializer(
                    user.security_events.order_by("-occurred_at")[:5], many=True
                ).data,
            },
            request=request,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Identity Security"])
class SecurityEventsView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        return paginate(
            request,
            SecurityEventService().get_security_history(request.user),
            SecurityEventSerializer,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Account Management"])
class ContactChangeView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = ContactChangeSerializer
    contact_type = "email"

    def post(self, request):
        serializer = ContactChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        value = serializer.validated_data["value"]
        code = serializer.validated_data.get("code")
        require_recent_authentication(request)
        enforce_rate_limit(f"{self.contact_type}-change", str(request.user.id), 5, 3600)
        if not code:
            challenge, dev_code, normalized = AccountService().request_contact_change(
                request.user, value, self.contact_type, request
            )
            payload = {
                "verification_required": True,
                "challenge_id": str(challenge.id),
                "expires_at": challenge.expires_at.isoformat(),
                "destination": normalized,
            }
            payload.update(dev_otp_payload(dev_code))
            return success_response(
                payload,
                message=f"Verify the new {self.contact_type} address.",
                status_code=status.HTTP_201_CREATED,
                request=request,
            )
        from apps.identity.models import User

        normalized_value = (
            User.objects.normalize_email_identifier(value)
            if self.contact_type == "email"
            else User.objects.normalize_phone_identifier(value)
        )
        with transaction.atomic():
            VerificationService().verify_otp(
                normalized_value,
                self.contact_type,
                f"{self.contact_type}_change",
                code,
                request,
                expected_user=request.user,
            )
            AccountService().apply_contact_change(
                request.user, normalized_value, self.contact_type, request
            )
        return success_response(
            {"changed": True, self.contact_type: normalized_value},
            message=f"{self.contact_type.title()} changed successfully.",
            request=request,
        )


class EmailChangeView(ContactChangeView):
    contact_type = "email"


class PhoneChangeView(ContactChangeView):
    contact_type = "phone"


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Account Management"])
class DeactivateAccountView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = EmptySerializer

    def post(self, request):
        AccountService().deactivate_account(request.user, request)
        return success_response(
            {"account_status": "deactivated"}, message="Account deactivated.", request=request
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Account Management"])
class ReactivateAccountView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = ReactivateAccountSerializer

    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data["identifier"]
        password = serializer.validated_data["password"]
        code = serializer.validated_data.get("code")
        user = AuthenticationService().find_user(identifier)
        eligible = bool(
            user and user.account_status == "deactivated" and user.check_password(password)
        )
        if not eligible:
            return success_response(
                {"accepted": True},
                message="If the account is eligible, reactivation instructions have been sent.",
                request=request,
            )
        verification = VerificationService()
        if not code:
            destination_type = "email" if user.email else "phone"
            destination = user.email or user.phone_number
            challenge, dev_code = verification.create_otp(
                destination, destination_type, "login_verification", user=user, request=request
            )
            payload = {
                "verification_required": True,
                "challenge_id": str(challenge.id),
                "expires_at": challenge.expires_at.isoformat(),
            }
            payload.update(dev_otp_payload(dev_code))
            return success_response(
                payload,
                message="If the account is eligible, reactivation instructions have been sent.",
                status_code=status.HTTP_201_CREATED,
                request=request,
            )
        destination_type = "email" if user.email else "phone"
        with transaction.atomic():
            verification.verify_otp(
                user.email or user.phone_number,
                destination_type,
                "login_verification",
                code,
                request,
                expected_user=user,
            )
            AccountService().reactivate_account(user, request)
        SecurityEventService().record_event(
            "account_unlocked", user, request, metadata={"reason": "self_service_reactivation"}
        )
        return success_response(
            {"account_status": user.account_status},
            message="Account reactivated. You may now sign in.",
            request=request,
        )
