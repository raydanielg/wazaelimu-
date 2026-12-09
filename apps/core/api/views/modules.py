from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action

from apps.common.responses.standard import success_response
from apps.core.api.filters import ModuleFilter
from apps.core.api.serializers import ModuleRegistrySerializer
from apps.core.permissions.core_permissions import CorePermission
from apps.core.selectors.modules import modules_queryset
from apps.core.services import ModuleRegistryService


@extend_schema(tags=["Module Registry"])
class ModuleRegistryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = modules_queryset()
    serializer_class = ModuleRegistrySerializer
    permission_classes = (CorePermission,)
    filterset_class = ModuleFilter
    search_fields = ("code", "name", "description")
    ordering_fields = ("display_order", "code", "updated_at")
    lookup_field = "code"
    required_permissions = {
        "list": "view_module_registry",
        "retrieve": "view_module_registry",
        "dependencies": "view_module_registry",
        "health": "view_operational_health",
        "enable": "manage_module_registry",
        "disable": "manage_module_registry",
        "verify": "manage_module_registry",
    }

    def retrieve(self, request, *args, **kwargs):
        return success_response(self.get_serializer(self.get_object()).data, request=request)

    @action(detail=True, methods=("get",), url_path="dependencies")
    def dependencies(self, request, code=None):
        tree = ModuleRegistryService().get_dependency_tree(self.get_object().code)
        validation = ModuleRegistryService().validate_dependencies(self.get_object().code)
        return success_response({"tree": tree, "validation": validation}, request=request)

    @action(detail=True, methods=("get",), url_path="health")
    def health(self, request, code=None):
        module = self.get_object()
        validation = ModuleRegistryService().validate_dependencies(module.code)
        return success_response(
            {
                "code": module.code,
                "operational_status": module.operational_status,
                "dependencies": validation,
            },
            request=request,
        )

    @action(detail=True, methods=("post",), url_path="enable")
    def enable(self, request, code=None):
        module = ModuleRegistryService().update_module_status(
            self.get_object().code, True, actor=request.user
        )
        return success_response(
            self.get_serializer(module).data, message="Module enabled.", request=request
        )

    @action(detail=True, methods=("post",), url_path="disable")
    def disable(self, request, code=None):
        module = ModuleRegistryService().update_module_status(
            self.get_object().code, False, actor=request.user
        )
        return success_response(
            self.get_serializer(module).data, message="Module disabled.", request=request
        )

    @action(detail=False, methods=("post",), url_path="verify")
    def verify(self, request):
        return success_response(
            ModuleRegistryService().verify_registered_modules(),
            message="Module verification completed.",
            request=request,
        )
