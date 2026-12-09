from rest_framework import serializers

from apps.users.models import (
    CustomerProfile,
    NotificationPreference,
    ProfileAuditEvent,
    ProfilePrivacySetting,
    UserPreference,
    UserProfile,
)


class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = (
            "id",
            "display_name",
            "biography",
            "avatar_asset_reference",
            "visibility",
            "completion_percentage",
            "is_profile_complete",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "completion_percentage",
            "is_profile_complete",
            "created_at",
            "updated_at",
        )


class CustomerProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerProfile
        fields = (
            "id",
            "customer_status",
            "preferred_resource_formats",
            "learning_interest_references",
            "education_level_reference",
            "preferred_learning_language",
            "allow_personalized_recommendations",
            "completed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "customer_status", "completed_at", "created_at", "updated_at")


class PreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserPreference
        fields = (
            "preferred_language",
            "preferred_timezone",
            "date_format",
            "time_format",
            "accessibility_preferences",
            "interface_preferences",
            "discovery_preferences",
        )


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = ("notification_code", "channel", "is_enabled", "updated_at")


class PrivacySerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfilePrivacySetting
        fields = (
            "profile_visibility",
            "is_discoverable",
            "show_display_name",
            "show_biography",
            "show_avatar",
            "allow_personalized_recommendations",
            "updated_at",
        )


class AuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileAuditEvent
        fields = (
            "id",
            "actor",
            "subject",
            "event_type",
            "resource_type",
            "resource_id",
            "changed_fields",
            "reason",
            "correlation_id",
            "safe_metadata",
            "created_at",
        )
