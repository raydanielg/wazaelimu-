from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action

from apps.common.exceptions import DomainPermissionError
from apps.common.responses.standard import success_response
from apps.core.api.filters import CategoryFilter, SettingFilter
from apps.core.api.serializers import (
    PlatformSettingCreateSerializer,
    PlatformSettingSerializer,
    PlatformSettingUpdateSerializer,
    SettingCategorySerializer,
    SettingRevisionSerializer,
    SettingRollbackSerializer,
)
from apps.core.models import PlatformSetting
from apps.core.permissions.core_permissions import CorePermission
from apps.core.selectors.settings import categories_queryset, settings_queryset
from apps.core.services import SettingsService

from .base import BaseCoreViewSet


@extend_schema(tags=["Setting Categories"])
class SettingCategoryViewSet(BaseCoreViewSet):
    queryset = categories_queryset()
    serializer_class = SettingCategorySerializer
    permission_classes = (CorePermission,)
    filterset_class = CategoryFilter
    search_fields = ("name", "slug", "description")
    ordering_fields = ("display_order", "name", "created_at")
    required_permissions = {
        "list": "view_private_configuration",
        "retrieve": "view_private_configuration",
        "create": "create_configuration",
        "update": "update_configuration",
        "partial_update": "update_configuration",
        "destroy": "delete_configuration",
    }

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.is_system:
            raise DomainPermissionError("Protected system categories cannot be deleted.")
        return super().destroy(request, *args, **kwargs)


@extend_schema(tags=["Platform Settings"])
class PlatformSettingViewSet(BaseCoreViewSet):
    queryset = settings_queryset()
    serializer_class = PlatformSettingSerializer
    permission_classes = (CorePermission,)
    filterset_class = SettingFilter
    search_fields = ("key", "name", "description")
    ordering_fields = ("key", "updated_at", "created_at")
    required_permissions = {
        "list": "view_private_configuration",
        "retrieve": "view_private_configuration",
        "create": "create_configuration",
        "update": "update_configuration",
        "partial_update": "update_configuration",
        "destroy": "delete_configuration",
        "history": "view_configuration_history",
        "rollback": "rollback_configuration",
    }

    def create(self, request, *args, **kwargs):
        serializer = PlatformSettingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        setting = SettingsService().create_setting(serializer.validated_data, actor=request.user)
        return success_response(
            PlatformSettingSerializer(setting).data,
            message="Setting created successfully.",
            status_code=status.HTTP_201_CREATED,
            request=request,
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = PlatformSettingUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        setting = SettingsService().update_setting(
            instance.key,
            serializer.validated_data["value"],
            actor=request.user,
            reason=serializer.validated_data.get("reason", ""),
            expected_version=serializer.validated_data["expected_version"],
        )
        return success_response(
            PlatformSettingSerializer(setting).data,
            message="Configuration updated successfully.",
            request=request,
        )

    def destroy(self, request, *args, **kwargs):
        instance: PlatformSetting = self.get_object()
        if instance.is_required or not instance.is_editable:
            raise DomainPermissionError(
                "Required or protected settings cannot be deleted through ordinary operations."
            )
        with transaction.atomic():
            object_id = instance.id
            key = instance.key
            instance.delete()
            SettingsService().audit.record_configuration_change(
                action="setting.deleted",
                object_id=object_id,
                actor=request.user,
                metadata={"key": key},
            )
        return success_response(None, status_code=status.HTTP_204_NO_CONTENT, request=request)

    @extend_schema(tags=["Configuration History"])
    @action(detail=True, methods=("get",), url_path="history")
    def history(self, request, pk=None):
        setting = self.get_object()
        revisions = setting.revisions.select_related("actor").order_by("-created_at")
        page = self.paginate_queryset(revisions)
        serializer = SettingRevisionSerializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    @extend_schema(tags=["Configuration History"])
    @action(detail=True, methods=("post",), url_path="rollback")
    def rollback(self, request, pk=None):
        setting = self.get_object()
        serializer = SettingRollbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = SettingsService().rollback_setting(
            setting.key,
            serializer.validated_data["version"],
            actor=request.user,
            reason=serializer.validated_data.get("reason", ""),
        )
        return success_response(
            PlatformSettingSerializer(updated).data,
            message="Setting rolled back successfully.",
            request=request,
        )
