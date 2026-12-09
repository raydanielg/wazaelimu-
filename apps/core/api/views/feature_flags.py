from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action

from apps.common.responses.standard import success_response
from apps.core.api.filters import FeatureFlagFilter
from apps.core.api.serializers import FeatureFlagEvaluateSerializer, FeatureFlagSerializer
from apps.core.models import FeatureFlag
from apps.core.permissions.core_permissions import CorePermission
from apps.core.services import FeatureFlagService

from .base import BaseCoreViewSet


@extend_schema(tags=["Feature Flags"])
class FeatureFlagViewSet(BaseCoreViewSet):
    queryset = FeatureFlag.objects.all()
    serializer_class = FeatureFlagSerializer
    permission_classes = (CorePermission,)
    filterset_class = FeatureFlagFilter
    search_fields = ("key", "name", "description")
    ordering_fields = ("key", "updated_at", "created_at")
    required_permissions = {
        "list": "manage_feature_flags",
        "retrieve": "manage_feature_flags",
        "create": "manage_feature_flags",
        "update": "manage_feature_flags",
        "partial_update": "manage_feature_flags",
        "destroy": "manage_feature_flags",
        "enable": "manage_feature_flags",
        "disable": "manage_feature_flags",
        "evaluate": "evaluate_feature_flags",
    }

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        flag = FeatureFlagService().create_or_update_flag(
            serializer.validated_data, actor=request.user
        )
        return success_response(
            self.get_serializer(flag).data,
            message="Feature flag saved successfully.",
            status_code=status.HTTP_201_CREATED,
            request=request,
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(
            instance, data=request.data, partial=kwargs.get("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        data = {
            "key": instance.key,
            "name": instance.name,
            "description": instance.description,
            "is_enabled": instance.is_enabled,
            "environment": instance.environment,
            "rollout_percentage": instance.rollout_percentage,
            "targeting_rules": instance.targeting_rules,
            "starts_at": instance.starts_at,
            "ends_at": instance.ends_at,
            "default_value": instance.default_value,
            "is_public": instance.is_public,
        }
        data.update(serializer.validated_data)
        data["key"] = instance.key
        flag = FeatureFlagService().create_or_update_flag(data, actor=request.user)
        return success_response(
            self.get_serializer(flag).data,
            message="Feature flag updated successfully.",
            request=request,
        )

    @action(detail=True, methods=("post",), url_path="enable")
    def enable(self, request, pk=None):
        flag = FeatureFlagService().enable_flag(self.get_object().key, actor=request.user)
        return success_response(
            self.get_serializer(flag).data, message="Feature flag enabled.", request=request
        )

    @action(detail=True, methods=("post",), url_path="disable")
    def disable(self, request, pk=None):
        flag = FeatureFlagService().disable_flag(self.get_object().key, actor=request.user)
        return success_response(
            self.get_serializer(flag).data, message="Feature flag disabled.", request=request
        )

    @action(detail=True, methods=("post",), url_path="evaluate")
    def evaluate(self, request, pk=None):
        flag = self.get_object()
        serializer = FeatureFlagEvaluateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = FeatureFlagService().evaluate_flag(
            flag.key,
            context=serializer.validated_data.get("context", {}),
            default=serializer.validated_data.get("default", False),
        )
        return success_response({"key": flag.key, "enabled": result}, request=request)
