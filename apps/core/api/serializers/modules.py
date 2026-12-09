from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.models import ModuleRegistry


class ModuleDependencySerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class ModuleRegistrySerializer(serializers.ModelSerializer):
    dependency_codes = serializers.SerializerMethodField()

    class Meta:
        model = ModuleRegistry
        fields = (
            "id",
            "code",
            "name",
            "description",
            "version",
            "group",
            "app_label",
            "dependency_codes",
            "installation_status",
            "operational_status",
            "is_enabled",
            "is_critical",
            "initialization_status",
            "display_order",
            "api_namespace",
            "documentation_reference",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_dependency_codes(self, obj):
        return [
            dependency.depends_on.code
            for dependency in obj.dependencies.select_related("depends_on")
        ]
