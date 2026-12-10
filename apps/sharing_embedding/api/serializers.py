from rest_framework import serializers

from apps.sharing_embedding.models import (
    EMBED_CONTENT_MODES,
    EMBED_MODES,
    SHARE_CHANNELS,
    EmbedAllowedDomain,
    EmbedConfiguration,
    ShareConfiguration,
)


class ShareConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShareConfiguration
        fields = (
            "resource_id",
            "share_enabled",
            "public_metadata_enabled",
            "public_preview_enabled",
            "social_preview_enabled",
            "default_share_title",
            "default_share_description",
            "allowed_share_channels",
            "administratively_disabled",
            "updated_at",
        )
        read_only_fields = ("resource_id", "administratively_disabled", "updated_at")

    def validate_allowed_share_channels(self, value):
        if (
            not isinstance(value, list)
            or len(value) != len(set(value))
            or any(item not in SHARE_CHANNELS for item in value)
        ):
            raise serializers.ValidationError("Share channels are invalid.")
        return value


class ShareConfigurationPatchSerializer(serializers.Serializer):
    share_enabled = serializers.BooleanField(required=False)
    public_metadata_enabled = serializers.BooleanField(required=False)
    public_preview_enabled = serializers.BooleanField(required=False)
    social_preview_enabled = serializers.BooleanField(required=False)
    default_share_title = serializers.CharField(max_length=100, required=False, allow_blank=True)
    default_share_description = serializers.CharField(
        max_length=240, required=False, allow_blank=True
    )
    allowed_share_channels = serializers.ListField(
        child=serializers.ChoiceField(choices=SHARE_CHANNELS), required=False
    )


class EmbedConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmbedConfiguration
        fields = (
            "resource_id",
            "enabled",
            "embed_mode",
            "domain_content_mode",
            "allow_public_preview",
            "require_authentication",
            "allow_full_content",
            "administratively_disabled",
            "updated_at",
        )
        read_only_fields = (
            "resource_id",
            "require_authentication",
            "allow_full_content",
            "administratively_disabled",
            "updated_at",
        )


class EmbedConfigurationPatchSerializer(serializers.Serializer):
    enabled = serializers.BooleanField(required=False)
    embed_mode = serializers.ChoiceField(choices=EMBED_MODES, required=False)
    domain_content_mode = serializers.ChoiceField(
        choices=EMBED_CONTENT_MODES, required=False, allow_blank=True
    )
    allow_public_preview = serializers.BooleanField(required=False)
    require_authentication = serializers.BooleanField(required=False)
    allow_full_content = serializers.BooleanField(required=False)


class DomainCreateSerializer(serializers.Serializer):
    domain = serializers.CharField(max_length=253)


class EmbedAllowedDomainSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmbedAllowedDomain
        fields = (
            "id",
            "domain",
            "normalized_domain",
            "status",
            "verification_status",
            "created_at",
        )
        read_only_fields = fields


class SharingReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300)
