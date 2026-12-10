from rest_framework import serializers

from apps.reader_player.models import LearningProgress, PlayerSession, ReaderSession


class SessionStartSerializer(serializers.Serializer):
    resource_version_id = serializers.UUIDField()
    client_platform = serializers.ChoiceField(
        choices=("web", "android", "ios", "embedded", "other"), default="web"
    )
    device_reference = serializers.CharField(max_length=160, required=False, allow_blank=True)


class ResourceVersionQuerySerializer(serializers.Serializer):
    resource_version_id = serializers.UUIDField()


class ReaderProgressUpdateSerializer(serializers.Serializer):
    event_id = serializers.UUIDField()
    sequence_number = serializers.IntegerField(min_value=1)
    page = serializers.IntegerField(min_value=1)
    expected_progress_version = serializers.IntegerField(min_value=0)
    occurred_at = serializers.DateTimeField(required=False, allow_null=True)


class PlayerHeartbeatSerializer(serializers.Serializer):
    sequence_number = serializers.IntegerField(min_value=1)
    position_seconds = serializers.IntegerField(min_value=0)


class LearningProgressSerializer(serializers.ModelSerializer):
    class Meta:
        model = LearningProgress
        fields = (
            "id",
            "resource_id",
            "resource_version_id",
            "content_type",
            "last_position",
            "position_unit",
            "completion_percentage",
            "last_opened_at",
            "last_activity_at",
            "completed_at",
            "progress_version",
            "updated_at",
        )


class ReaderSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReaderSession
        fields = (
            "id",
            "resource_id",
            "resource_version_id",
            "content_format",
            "page_count",
            "session_status",
            "opened_at",
            "last_activity_at",
            "expires_at",
            "max_expires_at",
        )


class PlayerSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlayerSession
        fields = (
            "id",
            "resource_id",
            "resource_version_id",
            "session_status",
            "started_at",
            "last_heartbeat_at",
            "last_valid_position_seconds",
            "duration_seconds_snapshot",
            "expires_at",
            "ended_at",
            "failure_code",
        )


class ContinueLearningSerializer(serializers.Serializer):
    resource_id = serializers.UUIDField()
    resource_version_id = serializers.UUIDField()
    resource_title = serializers.CharField(allow_blank=True)
    resource_type = serializers.CharField(allow_blank=True)
    creator_display_name = serializers.CharField(allow_blank=True)
    thumbnail_reference = serializers.UUIDField(allow_null=True)
    content_type = serializers.ChoiceField(choices=("ebook", "video"))
    last_position = serializers.CharField()
    position_unit = serializers.CharField()
    completion_percentage = serializers.CharField()
    last_opened_at = serializers.DateTimeField()
    last_activity_at = serializers.DateTimeField()
    completed_at = serializers.DateTimeField(allow_null=True)
    progress_version = serializers.IntegerField()
    session_status = serializers.CharField()
    resource_availability = serializers.CharField()
    can_resume = serializers.BooleanField()
    resume_block_reason = serializers.CharField(allow_blank=True)


class DownloadAuthorizationSerializer(serializers.Serializer):
    resource_version_id = serializers.UUIDField()


class ReaderConfigurationSerializer(serializers.Serializer):
    format = serializers.CharField()
    page_count = serializers.IntegerField()
    supported_progress_unit = serializers.CharField()
    initial_position = serializers.DecimalField(max_digits=12, decimal_places=3)
    progress_version = serializers.IntegerField()


class PlayerConfigurationSerializer(serializers.Serializer):
    resource_id = serializers.UUIDField()
    resource_version_id = serializers.UUIDField()
    playback_available = serializers.BooleanField()
    reason_code = serializers.CharField(allow_blank=True)
    captions = serializers.ListField(child=serializers.DictField())
    quality_profiles = serializers.ListField(child=serializers.DictField())


class ReaderSessionStartResponseSerializer(serializers.Serializer):
    session = ReaderSessionSerializer()
    progress = LearningProgressSerializer(allow_null=True)
    page_count = serializers.IntegerField()
    delivery = serializers.DictField()


class DeliveryResponseSerializer(serializers.Serializer):
    token = serializers.CharField()
    expires_seconds = serializers.IntegerField()
    delivery_url = serializers.CharField()


class AdminSessionRevokeSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300)
