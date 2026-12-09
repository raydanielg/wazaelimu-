import uuid

from django.conf import settings
from django.db import models


class Base(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class UserProfile(Base):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    display_name = models.CharField(max_length=120, blank=True)
    biography = models.TextField(max_length=1000, blank=True)
    avatar_asset_reference = models.UUIDField(null=True, blank=True)
    visibility = models.CharField(
        max_length=20,
        choices=(("private", "Private"), ("limited", "Limited"), ("public", "Public")),
        default="private",
    )
    completion_percentage = models.PositiveSmallIntegerField(default=0)
    is_profile_complete = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)


class CustomerProfile(Base):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="customer_profile"
    )
    customer_status = models.CharField(max_length=30, default="active")
    preferred_resource_formats = models.JSONField(default=list, blank=True)
    learning_interest_references = models.JSONField(default=list, blank=True)
    education_level_reference = models.UUIDField(null=True, blank=True)
    preferred_learning_language = models.CharField(max_length=20, default="en")
    allow_personalized_recommendations = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)


class UserPreference(Base):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preferences"
    )
    preferred_language = models.CharField(max_length=20, default="en")
    preferred_timezone = models.CharField(max_length=64, default="Africa/Dar_es_Salaam")
    date_format = models.CharField(max_length=20, default="iso")
    time_format = models.CharField(max_length=10, default="24h")
    accessibility_preferences = models.JSONField(default=dict, blank=True)
    interface_preferences = models.JSONField(default=dict, blank=True)
    discovery_preferences = models.JSONField(default=dict, blank=True)


class NotificationPreference(Base):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_preferences"
    )
    notification_code = models.CharField(max_length=100)
    channel = models.CharField(max_length=20)
    is_enabled = models.BooleanField(default=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("user", "notification_code", "channel"),
                name="users_notification_pref_unique",
            ),
        )


class ProfilePrivacySetting(Base):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="privacy_settings"
    )
    profile_visibility = models.CharField(max_length=20, default="private")
    is_discoverable = models.BooleanField(default=False)
    show_display_name = models.BooleanField(default=False)
    show_biography = models.BooleanField(default=False)
    show_avatar = models.BooleanField(default=False)
    allow_personalized_recommendations = models.BooleanField(default=False)


class ProfileAuditEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="profile_audit_actions",
    )
    subject = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile_audit_events"
    )
    event_type = models.CharField(max_length=80, db_index=True)
    resource_type = models.CharField(max_length=60, blank=True)
    resource_id = models.UUIDField(null=True, blank=True)
    changed_fields = models.JSONField(default=list, blank=True)
    reason = models.TextField(blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
