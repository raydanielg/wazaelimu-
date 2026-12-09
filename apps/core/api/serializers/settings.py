from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.models import PlatformSetting, SettingRevision

from .categories import SettingCategorySerializer

REDACTED = {"redacted": True}


class PlatformSettingSerializer(serializers.ModelSerializer):
    category = SettingCategorySerializer(read_only=True)
    default_value = serializers.SerializerMethodField()
    current_value = serializers.SerializerMethodField()

    class Meta:
        model = PlatformSetting
        fields = (
            "id",
            "category",
            "key",
            "name",
            "description",
            "data_type",
            "default_value",
            "current_value",
            "validation_schema",
            "is_public",
            "is_editable",
            "is_required",
            "is_sensitive",
            "is_active",
            "cache_ttl",
            "version",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "version", "created_by", "updated_by", "created_at", "updated_at")

    @extend_schema_field(serializers.JSONField())
    def get_default_value(self, obj):
        return REDACTED if obj.is_sensitive else obj.default_value

    @extend_schema_field(serializers.JSONField())
    def get_current_value(self, obj):
        return REDACTED if obj.is_sensitive else obj.current_value


class PlatformSettingCreateSerializer(serializers.Serializer):
    category = serializers.PrimaryKeyRelatedField(
        queryset=PlatformSetting._meta.get_field("category").remote_field.model.objects.all()
    )
    key = serializers.CharField(max_length=180)
    name = serializers.CharField(max_length=180)
    description = serializers.CharField(required=False, allow_blank=True)
    data_type = serializers.ChoiceField(
        choices=PlatformSetting._meta.get_field("data_type").choices, default="string"
    )
    default_value = serializers.JSONField(required=False, allow_null=True)
    current_value = serializers.JSONField(required=False, allow_null=True)
    validation_schema = serializers.JSONField(required=False, default=dict)
    is_public = serializers.BooleanField(default=False)
    is_editable = serializers.BooleanField(default=True)
    is_required = serializers.BooleanField(default=False)
    is_sensitive = serializers.BooleanField(default=False)
    is_active = serializers.BooleanField(default=True)
    cache_ttl = serializers.IntegerField(min_value=0, default=300)
    change_reason = serializers.CharField(required=False, allow_blank=True)


class PlatformSettingUpdateSerializer(serializers.Serializer):
    value = serializers.JSONField(required=True, allow_null=True)
    expected_version = serializers.IntegerField(min_value=1, required=True)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class SettingRollbackSerializer(serializers.Serializer):
    version = serializers.IntegerField(min_value=1)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class SettingRevisionSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True, default=None)

    class Meta:
        model = SettingRevision
        fields = (
            "id",
            "setting",
            "version",
            "previous_value",
            "new_value",
            "change_reason",
            "actor",
            "actor_username",
            "source",
            "correlation_id",
            "created_at",
        )
        read_only_fields = fields
