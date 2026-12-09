import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.identity.services.utils import decrypt_value, encrypt_value, secret_digest
from apps.notifications.constants import (
    CLASSIFICATIONS,
    DELIVERY_STATUSES,
    MESSAGE_STATUSES,
    OUTBOX_STATUSES,
    TEMPLATE_STATUSES,
)

USER = settings.AUTH_USER_MODEL


def notification_reference():
    return "NTF-" + uuid.uuid4().hex[:24].upper()


class Base(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class NotificationCategory(Base):
    code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    owning_module = models.CharField(max_length=80)
    classification = models.CharField(max_length=30, choices=CLASSIFICATIONS)
    priority = models.CharField(max_length=20, default="normal")
    allowed_channels = models.JSONField(default=list)
    default_channels = models.JSONField(default=list)
    is_mandatory = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    requires_verified_contact = models.BooleanField(default=True)
    requires_marketing_consent = models.BooleanField(default=False)
    preference_required = models.BooleanField(default=False)
    retention_policy_reference = models.CharField(max_length=100, blank=True)


class NotificationEventDefinition(Base):
    event_code = models.CharField(max_length=120, unique=True)
    owning_module = models.CharField(max_length=80)
    category = models.ForeignKey(NotificationCategory, on_delete=models.PROTECT)
    description = models.TextField(blank=True)
    recipient_rule = models.CharField(max_length=80, default="recipient_user")
    supported_channels = models.JSONField(default=list)
    priority = models.CharField(max_length=20, default="normal")
    required_variables = models.JSONField(default=list)
    idempotency_strategy = models.CharField(max_length=80, default="source_event_id")
    expiry_seconds = models.PositiveIntegerField(default=259200)
    consent_classification = models.CharField(max_length=30, default="transactional")
    is_active = models.BooleanField(default=True, db_index=True)


class NotificationTemplate(Base):
    code = models.CharField(max_length=120, unique=True)
    category = models.ForeignKey(
        NotificationCategory, on_delete=models.PROTECT, related_name="templates"
    )
    name = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    owning_module = models.CharField(max_length=80)
    classification = models.CharField(max_length=30, choices=CLASSIFICATIONS)
    status = models.CharField(max_length=20, choices=TEMPLATE_STATUSES, default="draft")
    current_version = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_notification_templates",
    )
    updated_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_notification_templates",
    )


class NotificationTemplateVersion(Base):
    template = models.ForeignKey(
        NotificationTemplate, on_delete=models.CASCADE, related_name="versions"
    )
    version_number = models.PositiveIntegerField()
    locale = models.CharField(max_length=20, default="en")
    channel = models.CharField(max_length=20)
    subject_template = models.CharField(max_length=240, blank=True)
    title_template = models.CharField(max_length=240, blank=True)
    body_text_template = models.TextField()
    body_html_template = models.TextField(blank=True)
    variable_schema = models.JSONField(default=dict)
    content_hash = models.CharField(max_length=64)
    status = models.CharField(max_length=20, choices=TEMPLATE_STATUSES, default="draft")
    published_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("template", "version_number", "locale", "channel"),
                name="notification_template_version_unique",
            ),
        )


class NotificationMessage(Base):
    notification_reference = models.CharField(
        max_length=60, unique=True, default=notification_reference
    )
    event_code = models.CharField(max_length=120, db_index=True)
    category = models.ForeignKey(NotificationCategory, on_delete=models.PROTECT)
    source_module = models.CharField(max_length=80)
    source_event_id = models.CharField(max_length=120, blank=True)
    idempotency_key = models.CharField(max_length=160)
    recipient_user = models.ForeignKey(
        USER, on_delete=models.CASCADE, related_name="notification_messages"
    )
    template = models.ForeignKey(
        NotificationTemplate, null=True, blank=True, on_delete=models.SET_NULL
    )
    template_version = models.ForeignKey(
        NotificationTemplateVersion, null=True, blank=True, on_delete=models.SET_NULL
    )
    locale = models.CharField(max_length=20, default="en")
    priority = models.CharField(max_length=20, default="normal")
    safe_context = models.JSONField(default=dict)
    title_snapshot = models.CharField(max_length=240, blank=True)
    in_app_body_snapshot = models.TextField(blank=True)
    action_type = models.CharField(max_length=60, blank=True)
    action_reference = models.CharField(max_length=240, blank=True)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=30, choices=MESSAGE_STATUSES, default="accepted", db_index=True
    )
    read_at = models.DateTimeField(null=True, blank=True)
    dismissed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("source_module", "event_code", "idempotency_key", "recipient_user"),
                name="notification_message_idempotent_unique",
            ),
        )
        indexes = (
            models.Index(fields=("recipient_user", "status", "created_at")),
            models.Index(fields=("recipient_user", "read_at", "dismissed_at")),
        )


class NotificationDeliveryAttempt(Base):
    notification_message = models.ForeignKey(
        NotificationMessage, on_delete=models.CASCADE, related_name="delivery_attempts"
    )
    channel = models.CharField(max_length=20)
    provider = models.CharField(max_length=60)
    provider_message_reference = models.CharField(max_length=180, blank=True, db_index=True)
    attempt_number = models.PositiveIntegerField(default=1)
    status = models.CharField(
        max_length=30, choices=DELIVERY_STATUSES, default="pending", db_index=True
    )
    queued_at = models.DateTimeField(default=timezone.now)
    submitted_at = models.DateTimeField(null=True, blank=True)
    provider_accepted_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=80, blank=True)
    safe_error_message = models.CharField(max_length=300, blank=True)
    provider_response_metadata_redacted = models.JSONField(default=dict, blank=True)
    payload_ciphertext = models.TextField(blank=True)
    payload_expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (
            models.Index(fields=("status", "next_retry_at")),
            models.Index(fields=("provider", "provider_message_reference")),
        )


class NotificationOutbox(Base):
    message = models.ForeignKey(
        NotificationMessage, on_delete=models.CASCADE, related_name="outbox_entries"
    )
    delivery_attempt = models.ForeignKey(
        NotificationDeliveryAttempt,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="outbox_entries",
    )
    event_code = models.CharField(max_length=120)
    source_module = models.CharField(max_length=80)
    source_event_id = models.CharField(max_length=120, blank=True)
    idempotency_key = models.CharField(max_length=160)
    payload_reference = models.CharField(max_length=160, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=30, choices=OUTBOX_STATUSES, default="pending", db_index=True
    )
    attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now, db_index=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=80, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("message", "delivery_attempt"), name="notification_outbox_attempt_unique"
            ),
        )
        indexes = (models.Index(fields=("status", "next_attempt_at")),)


class NotificationDevice(Base):
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="notification_devices")
    installation_id = models.UUIDField(default=uuid.uuid4)
    platform = models.CharField(max_length=20)
    provider = models.CharField(max_length=30, default="fcm")
    encrypted_device_token = models.TextField()
    token_fingerprint = models.CharField(max_length=64, db_index=True)
    app_version = models.CharField(max_length=40, blank=True)
    device_model = models.CharField(max_length=120, blank=True)
    locale = models.CharField(max_length=20, default="en")
    is_active = models.BooleanField(default=True, db_index=True)
    registered_at = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("token_fingerprint", "is_active"),
                condition=models.Q(is_active=True),
                name="one_active_notification_device_token",
            ),
        )
        indexes = (models.Index(fields=("user", "is_active", "platform")),)

    def set_token(self, raw):
        self.encrypted_device_token = encrypt_value(raw)
        self.token_fingerprint = secret_digest(raw)

    def get_token(self):
        return decrypt_value(self.encrypted_device_token)


class NotificationProviderEvent(Base):
    provider = models.CharField(max_length=60, db_index=True)
    provider_event_id = models.CharField(max_length=160)
    provider_message_reference = models.CharField(max_length=180, blank=True)
    event_type = models.CharField(max_length=80)
    normalized_status = models.CharField(max_length=30, blank=True)
    payload_hash = models.CharField(max_length=64)
    safe_metadata = models.JSONField(default=dict, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("provider", "provider_event_id"), name="notification_provider_event_unique"
            ),
        )


class NotificationSchedule(Base):
    event_definition = models.JSONField(default=dict)
    scheduled_at = models.DateTimeField(db_index=True)
    timezone_name = models.CharField(max_length=80, default="UTC")
    status = models.CharField(max_length=20, default="pending", db_index=True)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    executed_at = models.DateTimeField(null=True, blank=True)


class NotificationSuppression(Base):
    user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.CASCADE)
    category = models.ForeignKey(
        NotificationCategory, null=True, blank=True, on_delete=models.CASCADE
    )
    channel = models.CharField(max_length=20, blank=True)
    destination_digest = models.CharField(max_length=64, blank=True)
    reason_code = models.CharField(max_length=80)
    active = models.BooleanField(default=True, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True)


class NotificationAuditEvent(Base):
    actor = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    subject_user = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="notification_audit_subjects",
    )
    message = models.ForeignKey(
        NotificationMessage, null=True, blank=True, on_delete=models.SET_NULL
    )
    action = models.CharField(max_length=100, db_index=True)
    safe_metadata = models.JSONField(default=dict, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
