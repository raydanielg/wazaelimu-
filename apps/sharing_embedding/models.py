import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

SHARE_CHANNELS = ("copy_link", "whatsapp", "facebook", "x", "email")
EMBED_MODES = (
    ("metadata_card", "Public metadata card"),
    ("public_preview", "Public preview"),
    ("paid_authenticated", "Paid authenticated"),
    ("domain_restricted", "Domain restricted"),
    ("disabled", "Disabled"),
)
EMBED_CONTENT_MODES = ("metadata_card", "public_preview", "paid_authenticated")


class ShareConfiguration(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource_id = models.UUIDField(unique=True, db_index=True)
    share_enabled = models.BooleanField(default=False)
    public_metadata_enabled = models.BooleanField(default=False)
    public_preview_enabled = models.BooleanField(default=False)
    social_preview_enabled = models.BooleanField(default=False)
    default_share_title = models.CharField(max_length=100, blank=True)
    default_share_description = models.CharField(max_length=240, blank=True)
    default_share_image_reference = models.UUIDField(null=True, blank=True)
    allowed_share_channels = models.JSONField(default=list)
    share_policy = models.CharField(max_length=40, default="public_resource")
    administratively_disabled = models.BooleanField(default=False)
    administrative_reason = models.CharField(max_length=300, blank=True)
    administrative_previous_share_enabled = models.BooleanField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = (models.Index(fields=("share_enabled", "public_metadata_enabled")),)


class EmbedConfiguration(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource_id = models.UUIDField(unique=True, db_index=True)
    enabled = models.BooleanField(default=False)
    embed_mode = models.CharField(max_length=24, choices=EMBED_MODES, default="disabled")
    domain_content_mode = models.CharField(
        max_length=24, choices=(("", "Unspecified"),) + tuple((x, x) for x in EMBED_CONTENT_MODES),
        blank=True,
    )
    allow_public_preview = models.BooleanField(default=False)
    require_authentication = models.BooleanField(default=True)
    allow_full_content = models.BooleanField(default=False)
    administratively_disabled = models.BooleanField(default=False)
    administrative_reason = models.CharField(max_length=300, blank=True)
    administrative_previous_enabled = models.BooleanField(null=True, blank=True)
    administrative_previous_mode = models.CharField(max_length=24, blank=True)
    administrative_previous_domain_mode = models.CharField(max_length=24, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=Q(enabled=False) | ~Q(embed_mode="disabled"),
                name="sharing_enabled_embed_mode_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        embed_mode="domain_restricted",
                        domain_content_mode__in=EMBED_CONTENT_MODES,
                    )
                    | (~Q(embed_mode="domain_restricted") & Q(domain_content_mode=""))
                ),
                name="sharing_domain_mode_valid",
            ),
        )
        indexes = (models.Index(fields=("enabled", "embed_mode")),)


class EmbedAllowedDomain(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    configuration = models.ForeignKey(
        EmbedConfiguration, on_delete=models.CASCADE, related_name="allowed_domains"
    )
    domain = models.CharField(max_length=253)
    normalized_domain = models.CharField(max_length=253)
    status = models.CharField(
        max_length=16, choices=(("active", "Active"), ("disabled", "Disabled")), default="active"
    )
    verification_status = models.CharField(max_length=20, default="unverified")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("configuration", "normalized_domain"),
                name="sharing_embed_domain_unique",
            ),
        )
        indexes = (models.Index(fields=("configuration", "status")),)


class ShareConfigurationEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource_id = models.UUIDField(db_index=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    event_type = models.CharField(max_length=60, db_index=True)
    previous_configuration = models.JSONField(default=dict)
    new_configuration = models.JSONField(default=dict)
    reason = models.CharField(max_length=300, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def save(self, *args, **kwargs):
        if self.pk and type(self)._default_manager.filter(pk=self.pk).exists():
            raise ValueError("Sharing configuration history is append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Sharing configuration history cannot be deleted.")


class EmbedConfigurationEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource_id = models.UUIDField(db_index=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    event_type = models.CharField(max_length=60, db_index=True)
    previous_configuration = models.JSONField(default=dict)
    new_configuration = models.JSONField(default=dict)
    reason = models.CharField(max_length=300, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def save(self, *args, **kwargs):
        if self.pk and type(self)._default_manager.filter(pk=self.pk).exists():
            raise ValueError("Embed configuration history is append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Embed configuration history cannot be deleted.")


class EmbedSecurityEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource_id = models.UUIDField(db_index=True)
    configuration_id = models.UUIDField(null=True, blank=True, db_index=True)
    event_type = models.CharField(max_length=60, db_index=True)
    reason_code = models.CharField(max_length=80, blank=True)
    origin_domain = models.CharField(max_length=253, blank=True)
    session_reference = models.UUIDField(null=True, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

    def save(self, *args, **kwargs):
        if self.pk and type(self)._default_manager.filter(pk=self.pk).exists():
            raise ValueError("Embed security events are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Embed security events cannot be deleted.")


class EmbedRuntimeSession(models.Model):
    """Binds an embed request to a Module 15 session without owning its lifecycle."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource_id = models.UUIDField(db_index=True)
    configuration_id = models.UUIDField(db_index=True)
    viewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="embed_runtime_sessions"
    )
    module15_session_id = models.UUIDField(db_index=True)
    session_type = models.CharField(max_length=12, choices=(("reader", "Reader"), ("player", "Player")))
    origin_domain = models.CharField(max_length=253, blank=True)
    status = models.CharField(
        max_length=16,
        choices=(("active", "Active"), ("closed", "Closed"), ("revoked", "Revoked")),
        default="active",
        db_index=True,
    )
    expires_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_activity_at = models.DateTimeField(default=timezone.now)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("viewer", "status", "expires_at")),)


class SharingOutboxEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.UUIDField(default=uuid.uuid4, unique=True)
    idempotency_key = models.CharField(max_length=180, unique=True)
    resource_id = models.UUIDField(db_index=True)
    event_type = models.CharField(max_length=60, db_index=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=16, default="pending", db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("status", "available_at")),)
