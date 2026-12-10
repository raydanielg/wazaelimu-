import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

SESSION_PLATFORMS = (
    ("web", "Web"),
    ("android", "Android"),
    ("ios", "iOS"),
    ("embedded", "Embedded"),
    ("other", "Other"),
)
READER_STATES = (
    ("active", "Active"),
    ("paused", "Paused"),
    ("expired", "Expired"),
    ("closed", "Closed"),
    ("revoked", "Revoked"),
    ("failed", "Failed"),
)
PLAYER_STATES = (
    ("created", "Created"),
    ("active", "Active"),
    ("paused", "Paused"),
    ("interrupted", "Interrupted"),
    ("completed", "Completed"),
    ("expired", "Expired"),
    ("revoked", "Revoked"),
    ("failed", "Failed"),
    ("closed", "Closed"),
)
CONTENT_TYPES = (("ebook", "Ebook"), ("video", "Video"))
POSITION_UNITS = (("page", "Page"), ("second", "Second"))
SESSION_TYPES = (("reader", "Reader"), ("player", "Player"))


class ReaderSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reader_sessions"
    )
    resource_id = models.UUIDField(db_index=True)
    resource_version_id = models.UUIDField(db_index=True)
    entitlement_id = models.UUIDField(db_index=True)
    media_asset_id = models.UUIDField()
    content_format = models.CharField(max_length=20, default="pdf")
    page_count = models.PositiveIntegerField()
    device_reference_hash = models.CharField(max_length=64, blank=True)
    client_platform = models.CharField(max_length=16, choices=SESSION_PLATFORMS, default="web")
    session_status = models.CharField(
        max_length=16, choices=READER_STATES, default="active", db_index=True
    )
    opened_at = models.DateTimeField(default=timezone.now, db_index=True)
    last_activity_at = models.DateTimeField(default=timezone.now, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    max_expires_at = models.DateTimeField()
    closed_at = models.DateTimeField(null=True, blank=True)
    last_access_check_at = models.DateTimeField(null=True, blank=True)
    last_progress_sync_at = models.DateTimeField(null=True, blank=True)
    last_sequence_number = models.PositiveBigIntegerField(default=0)
    correlation_id = models.CharField(max_length=100, blank=True)
    failure_code = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=Q(expires_at__gt=F("opened_at")),
                name="reader_session_expiry_after_open",
            ),
            models.CheckConstraint(
                condition=Q(max_expires_at__gte=F("expires_at")),
                name="reader_session_max_expiry_valid",
            ),
        )
        indexes = (
            models.Index(fields=("user", "session_status", "expires_at")),
            models.Index(fields=("resource_id", "session_status")),
        )


class PlayerSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="player_sessions"
    )
    resource_id = models.UUIDField(db_index=True)
    resource_version_id = models.UUIDField(db_index=True)
    entitlement_id = models.UUIDField(db_index=True)
    media_asset_id = models.UUIDField()
    playback_provider = models.CharField(max_length=60, blank=True)
    playback_session_reference = models.CharField(max_length=160, blank=True)
    device_reference_hash = models.CharField(max_length=64, blank=True)
    client_platform = models.CharField(max_length=16, choices=SESSION_PLATFORMS, default="web")
    session_status = models.CharField(
        max_length=16, choices=PLAYER_STATES, default="created", db_index=True
    )
    started_at = models.DateTimeField(default=timezone.now, db_index=True)
    last_heartbeat_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_valid_position_seconds = models.PositiveIntegerField(default=0)
    duration_seconds_snapshot = models.PositiveIntegerField(null=True, blank=True)
    expires_at = models.DateTimeField(db_index=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    termination_reason = models.CharField(max_length=100, blank=True)
    last_access_check_at = models.DateTimeField(null=True, blank=True)
    last_progress_sync_at = models.DateTimeField(null=True, blank=True)
    last_sequence_number = models.PositiveBigIntegerField(default=0)
    correlation_id = models.CharField(max_length=100, blank=True)
    failure_code = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = (
            models.Index(fields=("user", "session_status", "expires_at")),
            models.Index(fields=("resource_id", "session_status")),
        )


class LearningProgress(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="learning_progress"
    )
    resource_id = models.UUIDField(db_index=True)
    resource_version_id = models.UUIDField(db_index=True)
    content_type = models.CharField(max_length=12, choices=CONTENT_TYPES)
    last_position = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    position_unit = models.CharField(max_length=12, choices=POSITION_UNITS)
    completion_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    last_opened_at = models.DateTimeField(default=timezone.now, db_index=True)
    last_activity_at = models.DateTimeField(default=timezone.now, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    last_session_type = models.CharField(max_length=12, choices=SESSION_TYPES)
    last_session_id = models.UUIDField()
    progress_version = models.PositiveBigIntegerField(default=0)
    sync_source = models.CharField(max_length=16, choices=SESSION_PLATFORMS, default="web")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("user", "resource_id", "resource_version_id", "content_type"),
                name="reader_player_progress_identity_unique",
            ),
            models.CheckConstraint(
                condition=Q(last_position__gte=0),
                name="reader_player_progress_nonnegative_position",
            ),
            models.CheckConstraint(
                condition=Q(completion_percentage__gte=0)
                & Q(completion_percentage__lte=100),
                name="reader_player_progress_percentage_range",
            ),
        )
        indexes = (
            models.Index(fields=("user", "-last_activity_at")),
            models.Index(fields=("user", "content_type", "completed_at")),
        )


class ProgressEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="progress_events"
    )
    session_type = models.CharField(max_length=12, choices=SESSION_TYPES)
    session_id = models.UUIDField(db_index=True)
    event_id = models.UUIDField()
    event_type = models.CharField(max_length=40)
    sequence_number = models.PositiveBigIntegerField()
    payload_hash = models.CharField(max_length=64)
    resource_id = models.UUIDField(db_index=True)
    resource_version_id = models.UUIDField(db_index=True)
    content_type = models.CharField(max_length=12, choices=CONTENT_TYPES)
    position_value = models.DecimalField(max_digits=12, decimal_places=3)
    position_unit = models.CharField(max_length=12, choices=POSITION_UNITS)
    completion_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    client_occurred_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("session_type", "session_id", "event_id"),
                name="reader_player_progress_event_unique",
            ),
            models.UniqueConstraint(
                fields=("session_type", "session_id", "sequence_number"),
                name="reader_player_progress_sequence_unique",
            ),
        )
        indexes = (models.Index(fields=("user", "resource_id", "-received_at")),)


class ConsumptionOutboxEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.UUIDField(default=uuid.uuid4, unique=True)
    idempotency_key = models.CharField(max_length=180, unique=True)
    event_type = models.CharField(max_length=60, db_index=True)
    aggregate_reference = models.CharField(max_length=64, db_index=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=16, default="pending", db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("status", "available_at")),)
