from rest_framework import serializers

from apps.core.models import MaintenanceWindow


class MaintenanceWindowSerializer(serializers.ModelSerializer):
    class Meta:
        model = MaintenanceWindow
        fields = (
            "id",
            "title",
            "reason",
            "internal_description",
            "public_message",
            "maintenance_type",
            "affected_scopes",
            "starts_at",
            "expected_ends_at",
            "actual_ended_at",
            "status",
            "is_emergency",
            "created_by",
            "activated_by",
            "deactivated_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "actual_ended_at",
            "status",
            "created_by",
            "activated_by",
            "deactivated_by",
            "created_at",
            "updated_at",
        )

    def validate_affected_scopes(self, value):
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise serializers.ValidationError("Affected scopes must be a list of scope names.")
        return value

    def validate_allowed_route_prefixes(self, value):
        if not isinstance(value, list) or not all(
            isinstance(item, str) and item.startswith("/") and len(item) <= 200 for item in value
        ):
            raise serializers.ValidationError(
                "Allowed route prefixes must be absolute path strings."
            )
        return value

    def validate(self, attrs):
        starts_at = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        expected_ends_at = attrs.get(
            "expected_ends_at", getattr(self.instance, "expected_ends_at", None)
        )
        if starts_at and expected_ends_at and expected_ends_at <= starts_at:
            raise serializers.ValidationError(
                {"expected_ends_at": "Expected completion must be after the start time."}
            )
        return attrs


class PublicMaintenanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = MaintenanceWindow
        fields = ("status", "public_message", "starts_at", "expected_ends_at")
