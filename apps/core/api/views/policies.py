from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action

from apps.common.responses.standard import success_response
from apps.core.api.filters import PolicyFilter
from apps.core.api.serializers import PlatformPolicyRevisionSerializer, PlatformPolicySerializer
from apps.core.models import PlatformPolicy
from apps.core.permissions.core_permissions import CorePermission
from apps.core.services import PolicyService

from .base import BaseCoreViewSet


@extend_schema(tags=["Platform Policies"])
class PlatformPolicyViewSet(BaseCoreViewSet):
    queryset = PlatformPolicy.objects.all()
    serializer_class = PlatformPolicySerializer
    permission_classes = (CorePermission,)
    filterset_class = PolicyFilter
    search_fields = ("key", "name", "description")
    ordering_fields = ("key", "updated_at", "created_at")
    required_permissions = {
        "list": "manage_platform_policies",
        "retrieve": "manage_platform_policies",
        "create": "manage_platform_policies",
        "update": "manage_platform_policies",
        "partial_update": "manage_platform_policies",
        "destroy": "manage_platform_policies",
        "history": "manage_platform_policies",
    }

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        policy = PolicyService().create_or_update_policy(
            serializer.validated_data, actor=request.user
        )
        return success_response(
            self.get_serializer(policy).data,
            message="Policy saved successfully.",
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
            "policy_type": instance.policy_type,
            "configuration": instance.configuration,
            "is_active": instance.is_active,
            "effective_from": instance.effective_from,
            "effective_until": instance.effective_until,
        }
        data.update(serializer.validated_data)
        data["key"] = instance.key
        policy = PolicyService().create_or_update_policy(
            data, actor=request.user, reason=request.data.get("reason", "")
        )
        return success_response(
            self.get_serializer(policy).data,
            message="Policy updated successfully.",
            request=request,
        )

    @action(detail=True, methods=("get",), url_path="history")
    def history(self, request, pk=None):
        policy = self.get_object()
        revisions = policy.revisions.select_related("actor").order_by("-created_at")
        page = self.paginate_queryset(revisions)
        serializer = PlatformPolicyRevisionSerializer(page, many=True)
        return self.get_paginated_response(serializer.data)
