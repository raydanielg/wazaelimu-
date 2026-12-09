from rest_framework import serializers

from apps.core.models import PlatformPolicy, PlatformPolicyRevision


class PlatformPolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = PlatformPolicy
        fields = (
            "id",
            "key",
            "name",
            "description",
            "policy_type",
            "configuration",
            "version",
            "is_active",
            "effective_from",
            "effective_until",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "version", "created_at", "updated_at")


class PlatformPolicyRevisionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlatformPolicyRevision
        fields = (
            "id",
            "policy",
            "version",
            "previous_configuration",
            "new_configuration",
            "change_reason",
            "actor",
            "correlation_id",
            "created_at",
        )
        read_only_fields = fields
