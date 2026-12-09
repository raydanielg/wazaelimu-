from rest_framework import serializers

from apps.core.models import FeatureFlag
from apps.core.services.feature_flag_service import FeatureFlagService


class FeatureFlagSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeatureFlag
        fields = (
            "id",
            "name",
            "key",
            "description",
            "is_enabled",
            "environment",
            "rollout_percentage",
            "targeting_rules",
            "starts_at",
            "ends_at",
            "default_value",
            "is_public",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_rollout_percentage(self, value):
        if value < 0 or value > 100:
            raise serializers.ValidationError("Rollout percentage must be between 0 and 100.")
        return value

    def validate_targeting_rules(self, value):
        return FeatureFlagService().validate_targeting_rules(value)

    def validate(self, attrs):
        starts_at = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends_at = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if starts_at and ends_at and ends_at <= starts_at:
            raise serializers.ValidationError({"ends_at": "End time must be after start time."})
        return attrs


class FeatureFlagEvaluateSerializer(serializers.Serializer):
    context = serializers.JSONField(required=False, default=dict)
    default = serializers.BooleanField(required=False, default=False)
