from django.conf import settings as django_settings
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.common.responses.standard import success_response
from apps.core.permissions.core_permissions import CorePermission
from apps.core.services import ConfigurationService, ModuleRegistryService


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Health & Operations"])
class LivenessView(APIView):
    permission_classes = (AllowAny,)
    throttle_scope = "anon"

    def get(self, request):
        return success_response({"status": "alive"}, request=request)


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Health & Operations"])
class ReadinessView(APIView):
    permission_classes = (AllowAny,)
    throttle_scope = "anon"

    def get(self, request):
        status_data = ConfigurationService().status()
        ready = status_data["database"]["available"] and status_data["cache"]["available"]
        return success_response(
            {"status": "ready" if ready else "not_ready", "dependencies": status_data},
            request=request,
            status_code=200 if ready else 503,
        )


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Health & Operations"])
class AdminHealthView(APIView):
    permission_classes = (CorePermission,)
    required_permission = "view_operational_health"

    def get(self, request):
        status_data = ConfigurationService().status()
        status_data.update(
            {
                "application": {
                    "version": getattr(django_settings, "APP_VERSION", "unknown"),
                    "build_id": getattr(django_settings, "BUILD_ID", "unknown"),
                    "environment": getattr(django_settings, "ENVIRONMENT", "development"),
                },
                "modules": ModuleRegistryService().verify_registered_modules(),
            }
        )
        return success_response(status_data, request=request)


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["Health & Operations"])
class ConfigurationStatusView(APIView):
    permission_classes = (CorePermission,)
    required_permission = "view_operational_health"

    def get(self, request):
        return success_response(ConfigurationService().status(), request=request)
