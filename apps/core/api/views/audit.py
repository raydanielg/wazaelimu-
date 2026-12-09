from drf_spectacular.utils import extend_schema
from rest_framework import viewsets

from apps.core.api.filters import AuditFilter
from apps.core.api.serializers import ConfigurationAuditEventSerializer
from apps.core.models import ConfigurationAuditEvent
from apps.core.permissions.core_permissions import CorePermission


@extend_schema(tags=["Configuration Audit"])
class ConfigurationAuditEventViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ConfigurationAuditEvent.objects.select_related("actor")
    serializer_class = ConfigurationAuditEventSerializer
    permission_classes = (CorePermission,)
    filterset_class = AuditFilter
    search_fields = ("action", "object_type", "object_id", "correlation_id")
    ordering_fields = ("created_at",)
    required_permissions = {
        "list": "view_configuration_audit",
        "retrieve": "view_configuration_audit",
    }

    def retrieve(self, request, *args, **kwargs):
        from apps.common.responses.standard import success_response

        return success_response(self.get_serializer(self.get_object()).data, request=request)
