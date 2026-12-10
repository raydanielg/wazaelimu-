from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.entitlements.models import Entitlement, EntitlementEvent, LibraryEntry


class LibraryEntrySerializer(serializers.ModelSerializer):
    entitlement_id = serializers.UUIDField(read_only=True)
    valid_until = serializers.DateTimeField(source="entitlement.valid_until", read_only=True)

    class Meta:
        model = LibraryEntry
        fields = (
            "id",
            "entitlement_id",
            "resource_id",
            "resource_version_id",
            "resource_title_snapshot",
            "creator_display_name_snapshot",
            "resource_format_snapshot",
            "thumbnail_reference",
            "purchase_date",
            "access_status",
            "available_access_types",
            "resource_visibility_status",
            "resource_lifecycle_status",
            "valid_until",
        )


class EntitlementSerializer(serializers.ModelSerializer):
    access_types = serializers.SerializerMethodField()

    class Meta:
        model = Entitlement
        fields = (
            "id",
            "resource_id",
            "resource_version_id",
            "source_order_reference",
            "source_order_item_reference",
            "grant_source",
            "scope_type",
            "status",
            "valid_from",
            "valid_until",
            "granted_at",
            "access_types",
        )

    @staticmethod
    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_access_types(entitlement):
        return list(
            entitlement.permissions.filter(enabled=True)
            .order_by("access_type")
            .values_list("access_type", flat=True)
        )


class AccessCheckSerializer(serializers.Serializer):
    access_type = serializers.ChoiceField(
        choices=("read", "stream", "download", "embed", "institutional")
    )
    resource_version_id = serializers.UUIDField(required=False, allow_null=True)


class InternalEventSerializer(serializers.Serializer):
    event_id = serializers.UUIDField()


class InternalAccessDecisionSerializer(serializers.Serializer):
    user_id = serializers.UUIDField()
    resource_id = serializers.UUIDField()
    resource_version_id = serializers.UUIDField(required=False, allow_null=True)
    access_type = serializers.ChoiceField(
        choices=("read", "stream", "download", "embed", "institutional")
    )
    scope_type = serializers.ChoiceField(
        choices=("account", "seat", "domain", "institution"), default="account"
    )
    scope_reference_id = serializers.UUIDField(required=False, allow_null=True)


class EntitlementActionSerializer(serializers.Serializer):
    reason_code = serializers.CharField(max_length=80)
    reason = serializers.CharField(max_length=500)

    def validate_reason(self, value):
        if not value.strip():
            raise serializers.ValidationError("Reason is required.")
        return value.strip()


class EntitlementEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = EntitlementEvent
        fields = (
            "id",
            "event_type",
            "previous_status",
            "new_status",
            "actor_type",
            "actor_id",
            "reason_code",
            "reason",
            "source_event_id",
            "correlation_id",
            "metadata",
            "created_at",
        )


class AccessDecisionSerializer(serializers.Serializer):
    allowed = serializers.BooleanField()
    reason_code = serializers.CharField()
    entitlement_id = serializers.UUIDField(allow_null=True)
    resource_id = serializers.UUIDField(allow_null=True)
    resource_version_id = serializers.UUIDField(allow_null=True)
    authorized_access_type = serializers.CharField(allow_null=True)
    valid_until = serializers.DateTimeField(allow_null=True)
    scope_type = serializers.CharField(allow_null=True)
    policy_version = serializers.CharField()
    decision_timestamp = serializers.DateTimeField()


class IntegrationResultSerializer(serializers.Serializer):
    processing_status = serializers.CharField()
    entitlement_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False
    )
    failure_code = serializers.CharField(required=False)
    access_changed = serializers.BooleanField(required=False)
    library_entries_updated = serializers.IntegerField(required=False)


class AdminEntitlementDetailSerializer(serializers.Serializer):
    entitlement = EntitlementSerializer()
    events = EntitlementEventSerializer(many=True)


class IntegrationExceptionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    source_module = serializers.CharField()
    source_event_id = serializers.UUIDField(allow_null=True)
    exception_type = serializers.CharField()
    safe_details = serializers.JSONField()
    created_at = serializers.DateTimeField()
