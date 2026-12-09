from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action

from apps.common.responses.standard import success_response
from apps.core.api.filters import MaintenanceFilter
from apps.core.api.serializers import MaintenanceWindowSerializer
from apps.core.permissions.core_permissions import CorePermission
from apps.core.selectors.maintenance import maintenance_queryset
from apps.core.services import MaintenanceService

from .base import BaseCoreViewSet


@extend_schema(tags=["Maintenance Management"])
class MaintenanceWindowViewSet(BaseCoreViewSet):
    queryset = maintenance_queryset()
    serializer_class = MaintenanceWindowSerializer
    permission_classes = (CorePermission,)
    filterset_class = MaintenanceFilter
    search_fields = ("title", "reason", "public_message")
    ordering_fields = ("starts_at", "expected_ends_at", "updated_at")
    required_permissions = {
        "list": "schedule_maintenance",
        "retrieve": "schedule_maintenance",
        "create": "schedule_maintenance",
        "activate": "activate_maintenance",
        "deactivate": "deactivate_maintenance",
        "active": "schedule_maintenance",
    }

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        window = MaintenanceService().schedule_maintenance(
            serializer.validated_data, actor=request.user
        )
        return success_response(
            self.get_serializer(window).data,
            message="Maintenance scheduled successfully.",
            status_code=status.HTTP_201_CREATED,
            request=request,
        )

    @action(detail=True, methods=("post",), url_path="activate")
    def activate(self, request, pk=None):
        window = MaintenanceService().activate_maintenance(self.get_object().id, actor=request.user)
        return success_response(
            self.get_serializer(window).data, message="Maintenance activated.", request=request
        )

    @action(detail=True, methods=("post",), url_path="deactivate")
    def deactivate(self, request, pk=None):
        window = MaintenanceService().deactivate_maintenance(
            self.get_object().id, actor=request.user
        )
        return success_response(
            self.get_serializer(window).data, message="Maintenance deactivated.", request=request
        )

    @action(detail=False, methods=("get",), url_path="active")
    def active(self, request):
        window = MaintenanceService().get_active_maintenance()
        return success_response(
            self.get_serializer(window).data if window else None, request=request
        )
