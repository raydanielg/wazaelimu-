from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access_control.services.authorization_service import AuthorizationService
from apps.common.responses.standard import success_response
from apps.identity.models import User
from apps.users.api.serializers import (
    CustomerProfileSerializer,
    NotificationPreferenceSerializer,
    PreferenceSerializer,
    PrivacySerializer,
    UserProfileSerializer,
)
from apps.users.exceptions import (
    MediaUnavailableError,
    ProfileNotFoundError,
    ProfilePermissionError,
)
from apps.users.models import (
    CustomerProfile,
)
from apps.users.services.profile_service import (
    CustomerProfileService,
    NotificationPreferenceService,
    PreferenceService,
    PrivacyService,
    ProfileCompletionService,
    ProfileInitializationService,
    ProfileService,
)


def need(req, code):
    if not AuthorizationService().has_permission(req.user, code, req):
        raise ProfilePermissionError()


def init_user(user):
    ProfileInitializationService().initialize(user)


class Base(APIView):
    permission_classes = (IsAuthenticated,)


@extend_schema(tags=["My Profile"])
class MyProfileView(Base):
    serializer_class = UserProfileSerializer

    def get(self, req):
        need(req, "users.profile.view_own")
        init_user(req.user)
        return success_response(UserProfileSerializer(req.user.profile).data, request=req)

    def patch(self, req):
        need(req, "users.profile.update_own")
        obj = ProfileService().update(req.user, req.user, req.data)
        return success_response(
            UserProfileSerializer(obj).data, message="Profile updated successfully.", request=req
        )


@extend_schema(tags=["My Profile"])
class CompletionView(Base):
    serializer_class = UserProfileSerializer

    def get(self, req):
        need(req, "users.profile.view_own")
        return success_response(ProfileCompletionService().calculate(req.user), request=req)

    def post(self, req):
        return self.get(req)


@extend_schema(tags=["Identity Updates"])
class NameView(Base):
    serializer_class = UserProfileSerializer

    def post(self, req):
        need(req, "users.profile.update_own")
        user = ProfileService().update_identity_name(
            req.user, req.user, req.data.get("first_name", ""), req.data.get("last_name", "")
        )
        return success_response(
            {"first_name": user.first_name, "last_name": user.last_name},
            message="Name updated.",
            request=req,
        )


@extend_schema(tags=["Customer Profile"])
class CustomerView(Base):
    serializer_class = CustomerProfileSerializer

    def get(self, req):
        need(req, "users.profile.manage_customer_profile")
        obj = CustomerProfile.objects.filter(user=req.user).first()
        if not obj:
            raise ProfileNotFoundError("Customer profile unavailable.")
        return success_response(CustomerProfileSerializer(obj).data, request=req)

    def patch(self, req):
        need(req, "users.profile.manage_customer_profile")
        return success_response(
            CustomerProfileSerializer(CustomerProfileService().update(req.user, req.data)).data,
            message="Customer profile updated.",
            request=req,
        )


@extend_schema(tags=["Customer Profile"])
class CustomerInitView(CustomerView):
    def post(self, req):
        need(req, "users.profile.manage_customer_profile")
        obj, created = CustomerProfileService().initialize(req.user)
        return success_response(
            CustomerProfileSerializer(obj).data,
            status_code=201 if created else 200,
            message="Customer profile initialized.",
            request=req,
        )


@extend_schema(tags=["User Preferences"])
class PreferenceView(Base):
    serializer_class = PreferenceSerializer

    def get(self, req):
        need(req, "users.profile.manage_preferences")
        init_user(req.user)
        return success_response(PreferenceSerializer(req.user.preferences).data, request=req)

    def patch(self, req):
        need(req, "users.profile.manage_preferences")
        return success_response(
            PreferenceSerializer(PreferenceService().update(req.user, req.data)).data,
            message="Preferences updated.",
            request=req,
        )


@extend_schema(tags=["Notification Preferences"])
class NotificationView(Base):
    serializer_class = NotificationPreferenceSerializer

    def get(self, req):
        need(req, "users.profile.manage_notification_preferences")
        init_user(req.user)
        return success_response(
            NotificationPreferenceSerializer(
                req.user.notification_preferences.all(), many=True
            ).data,
            request=req,
        )

    def patch(self, req):
        need(req, "users.profile.manage_notification_preferences")
        objs = NotificationPreferenceService().update(
            req.user, req.data.get("notification_code", ""), req.data.get("channels", {})
        )
        return success_response(
            NotificationPreferenceSerializer(objs, many=True).data,
            message="Notification preferences updated.",
            request=req,
        )


@extend_schema(tags=["Privacy Settings"])
class PrivacyView(Base):
    serializer_class = PrivacySerializer

    def get(self, req):
        need(req, "users.profile.manage_privacy")
        init_user(req.user)
        return success_response(PrivacySerializer(req.user.privacy_settings).data, request=req)

    def patch(self, req):
        need(req, "users.profile.manage_privacy")
        return success_response(
            PrivacySerializer(PrivacyService().update(req.user, req.data)).data,
            message="Privacy settings updated.",
            request=req,
        )


@extend_schema(tags=["Public Profiles"])
class PublicProfileView(Base):
    serializer_class = UserProfileSerializer

    def get(self, req, user_id):
        user = User.objects.filter(pk=user_id, is_active=True, account_status="active").first()
        data = ProfileService().public_projection(user) if user else None
        if data is None:
            raise ProfileNotFoundError("Public profile unavailable.")
        return success_response(data, request=req)


@extend_schema(tags=["Profile Media"])
class AvatarView(Base):
    serializer_class = UserProfileSerializer

    def post(self, req, *a, **k):
        raise MediaUnavailableError("Media module integration is not yet available.")

    def delete(self, req):
        need(req, "users.profile.manage_avatar")
        profile = req.user.profile
        profile.avatar_asset_reference = None
        profile.save(update_fields=("avatar_asset_reference", "updated_at"))
        return success_response({"removed": True}, status_code=204, request=req)


@extend_schema(tags=["Profile Administration"])
class AdminProfileView(Base):
    serializer_class = UserProfileSerializer

    def get(self, req, user_id):
        need(req, "users.admin.view_profiles")
        user = User.objects.filter(pk=user_id).first()
        if not user:
            raise ProfileNotFoundError("User profile unavailable.")
        init_user(user)
        return success_response(UserProfileSerializer(user.profile).data, request=req)
