from django.contrib import admin

from .models import (
    CustomerProfile,
    NotificationPreference,
    ProfileAuditEvent,
    ProfilePrivacySetting,
    UserPreference,
    UserProfile,
)


class RO(admin.ModelAdmin):
    actions = []

    def has_add_permission(self, r):
        return False

    def has_change_permission(self, r, obj=None):
        return False

    def has_delete_permission(self, r, obj=None):
        return False


@admin.register(UserProfile)
class UP(RO):
    list_display = (
        "user",
        "display_name",
        "visibility",
        "completion_percentage",
        "is_profile_complete",
        "updated_at",
    )
    search_fields = ("user__email", "display_name")
    list_filter = ("visibility", "is_profile_complete")


@admin.register(CustomerProfile)
class CP(RO):
    list_display = ("user", "customer_status", "allow_personalized_recommendations", "updated_at")
    search_fields = ("user__email",)


@admin.register(UserPreference)
class Pref(RO):
    list_display = (
        "user",
        "preferred_language",
        "preferred_timezone",
        "date_format",
        "time_format",
    )
    search_fields = ("user__email",)


@admin.register(NotificationPreference)
class NP(RO):
    list_display = ("user", "notification_code", "channel", "is_enabled")
    list_filter = ("notification_code", "channel", "is_enabled")
    search_fields = ("user__email",)


@admin.register(ProfilePrivacySetting)
class Priv(RO):
    list_display = (
        "user",
        "profile_visibility",
        "is_discoverable",
        "show_display_name",
        "show_avatar",
    )
    list_filter = ("profile_visibility", "is_discoverable")


@admin.register(ProfileAuditEvent)
class Audit(RO):
    list_display = ("event_type", "actor", "subject", "created_at")
    list_filter = ("event_type",)
    search_fields = ("actor__email", "subject__email", "correlation_id")
