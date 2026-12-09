from django.conf import settings as django_settings
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.common.responses.standard import success_response
from apps.core.api.serializers import PublicMaintenanceSerializer
from apps.core.models import FeatureFlag
from apps.core.services import FeatureFlagService, MaintenanceService, SettingsService


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Core Public"])
class PublicConfigView(APIView):
    permission_classes = (AllowAny,)

    def get(self, request):
        return success_response(SettingsService().get_public_settings(), request=request)


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Core Public"])
class PublicFeaturesView(APIView):
    permission_classes = (AllowAny,)

    def get(self, request):
        flags = FeatureFlag.objects.filter(is_public=True).only("key")
        data = {
            flag.key: FeatureFlagService().evaluate_flag(flag.key, context={}, default=False)
            for flag in flags
        }
        return success_response(data, request=request)


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Core Public"])
class PublicStatusView(APIView):
    permission_classes = (AllowAny,)

    def get(self, request):
        maintenance = MaintenanceService().evaluate_request(path=request.path)
        return success_response(
            {
                "status": "maintenance" if maintenance else "available",
                "environment": getattr(django_settings, "ENVIRONMENT", "development"),
                "version": getattr(django_settings, "APP_VERSION", "unknown"),
            },
            request=request,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Core Public"])
class PublicMaintenanceView(APIView):
    permission_classes = (AllowAny,)

    def get(self, request):
        maintenance = MaintenanceService().evaluate_request(path=request.path)
        return success_response(
            PublicMaintenanceSerializer(maintenance).data
            if maintenance
            else {"status": "available"},
            request=request,
        )
