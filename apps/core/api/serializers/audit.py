from rest_framework import serializers

from apps.core.models import ConfigurationAuditEvent


class ConfigurationAuditEventSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True, default=None)

    class Meta:
        model = ConfigurationAuditEvent
        fields = (
            "id",
            "actor",
            "actor_username",
            "action",
            "object_type",
            "object_id",
            "safe_metadata",
            "correlation_id",
            "source_ip",
            "created_at",
        )
        read_only_fields = fields
