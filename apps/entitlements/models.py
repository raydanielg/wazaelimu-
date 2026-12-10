import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q

GRANT_SOURCES = (
    ("purchase", "Purchase"),
    ("approved_free_access", "Approved free access"),
    ("institutional_license", "Institutional license"),
    ("authorized_manual_grant", "Authorized manual grant"),
    ("replacement_entitlement", "Replacement entitlement"),
)
ENTITLEMENT_STATUSES = (
    ("active", "Active"),
    ("suspended", "Suspended"),
    ("revoked", "Revoked"),
    ("expired", "Expired"),
    ("refunded", "Refunded"),
)
ACCESS_TYPES = (
    ("read", "Read"),
    ("stream", "Stream"),
    ("download", "Download"),
    ("embed", "Embed"),
    ("institutional", "Institutional"),
    ("configured_permission", "Configured permission"),
)
SCOPE_TYPES = (
    ("account", "Account"),
    ("seat", "Seat"),
    ("domain", "Domain"),
    ("institution", "Institution"),
)


class Entitlement(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="entitlements"
    )
    resource_id = models.UUIDField(db_index=True)
    resource_version_id = models.UUIDField(null=True, blank=True, db_index=True)
    source_order_id = models.UUIDField(db_index=True)
    source_order_item_id = models.UUIDField(db_index=True)
    source_order_reference = models.CharField(max_length=40, db_index=True)
    source_order_item_reference = models.CharField(max_length=40, db_index=True)
    source_payment_attempt_reference = models.CharField(max_length=120, db_index=True)
    grant_source = models.CharField(max_length=32, choices=GRANT_SOURCES)
    scope_type = models.CharField(max_length=20, choices=SCOPE_TYPES, default="account")
    scope_reference_id = models.UUIDField(db_index=True)
    status = models.CharField(
        max_length=20, choices=ENTITLEMENT_STATUSES, default="active", db_index=True
    )
    valid_from = models.DateTimeField()
    valid_until = models.DateTimeField(null=True, blank=True, db_index=True)
    granted_at = models.DateTimeField()
    activated_at = models.DateTimeField(null=True, blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    expired_at = models.DateTimeField(null=True, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)
    last_policy_evaluated_at = models.DateTimeField(null=True, blank=True)
    policy_version = models.CharField(max_length=40, default="1")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=(
                    "source_order_item_id",
                    "resource_id",
                    "scope_type",
                    "scope_reference_id",
                ),
                name="entitlements_source_item_scope_unique",
            ),
            models.CheckConstraint(
                condition=Q(valid_until__isnull=True) | Q(valid_until__gt=F("valid_from")),
                name="entitlements_validity_ordered",
            ),
        )
        indexes = (
            models.Index(fields=("owner", "status", "created_at")),
            models.Index(fields=("resource_id", "status", "valid_until")),
            models.Index(fields=("scope_type", "scope_reference_id", "status")),
        )


class EntitlementPermission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entitlement = models.ForeignKey(
        Entitlement, on_delete=models.PROTECT, related_name="permissions"
    )
    access_type = models.CharField(max_length=32, choices=ACCESS_TYPES)
    permission_code = models.CharField(max_length=100, blank=True)
    enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("entitlement", "access_type", "permission_code"),
                name="entitlements_permission_unique",
            ),
            models.CheckConstraint(
                condition=(
                    Q(access_type="configured_permission", permission_code__gt="")
                    | (~Q(access_type="configured_permission") & Q(permission_code=""))
                ),
                name="entitlements_configured_permission_code_required",
            ),
        )
        indexes = (models.Index(fields=("entitlement", "enabled", "access_type")),)


class EntitlementEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entitlement = models.ForeignKey(
        Entitlement, on_delete=models.PROTECT, related_name="events"
    )
    event_type = models.CharField(max_length=40, db_index=True)
    previous_status = models.CharField(max_length=20, blank=True)
    new_status = models.CharField(max_length=20, blank=True)
    actor_type = models.CharField(max_length=24, default="system")
    actor_id = models.UUIDField(null=True, blank=True)
    reason_code = models.CharField(max_length=80, blank=True)
    reason = models.CharField(max_length=500, blank=True)
    source_event_id = models.UUIDField(null=True, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("entitlement", "event_type", "source_event_id"),
                condition=Q(source_event_id__isnull=False),
                name="entitlements_event_source_unique",
            ),
        )
        indexes = (models.Index(fields=("entitlement", "created_at")),)

    def save(self, *args, **kwargs):
        if self.pk and type(self)._default_manager.filter(pk=self.pk).exists():
            raise ValueError("Entitlement history events are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Entitlement history events cannot be deleted.")


class EntitlementEventInbox(models.Model):
    PROCESSING_STATES = (
        ("received", "Received"),
        ("processing", "Processing"),
        ("processed", "Processed"),
        ("failed", "Failed"),
        ("rejected", "Rejected"),
        ("integrity_conflict", "Integrity conflict"),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_module = models.CharField(max_length=40)
    source_event_id = models.UUIDField()
    event_type = models.CharField(max_length=100)
    payload_hash = models.CharField(max_length=64)
    processing_status = models.CharField(
        max_length=24, choices=PROCESSING_STATES, default="received", db_index=True
    )
    received_at = models.DateTimeField(auto_now_add=True, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    failure_code = models.CharField(max_length=100, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)
    retry_count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("source_module", "source_event_id"),
                name="entitlements_source_event_unique",
            ),
        )
        indexes = (
            models.Index(fields=("processing_status", "received_at")),
            models.Index(fields=("source_module", "event_type", "received_at")),
        )


class EntitlementIntegrationException(models.Model):
    STATES = (("open", "Open"), ("resolved", "Resolved"), ("ignored", "Ignored"))

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_module = models.CharField(max_length=40)
    source_event_id = models.UUIDField(null=True, blank=True, db_index=True)
    exception_type = models.CharField(max_length=60, db_index=True)
    status = models.CharField(max_length=16, choices=STATES, default="open", db_index=True)
    safe_details = models.JSONField(default=dict, blank=True)
    assigned_to_reference = models.UUIDField(null=True, blank=True)
    resolution_reason = models.CharField(max_length=500, blank=True)
    resolved_by_reference = models.UUIDField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = (models.Index(fields=("status", "exception_type", "created_at")),)


class LibraryEntry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="library_entries"
    )
    entitlement = models.OneToOneField(
        Entitlement, on_delete=models.PROTECT, related_name="library_entry"
    )
    resource_id = models.UUIDField(db_index=True)
    resource_version_id = models.UUIDField(null=True, blank=True, db_index=True)
    source_order_id = models.UUIDField(db_index=True)
    source_order_item_id = models.UUIDField(db_index=True)
    resource_title_snapshot = models.CharField(max_length=240)
    normalized_title = models.CharField(max_length=240, db_index=True)
    creator_display_name_snapshot = models.CharField(max_length=180, blank=True)
    resource_format_snapshot = models.CharField(max_length=100, blank=True)
    thumbnail_reference = models.UUIDField(null=True, blank=True)
    purchase_date = models.DateTimeField(db_index=True)
    access_status = models.CharField(max_length=20, db_index=True)
    available_access_types = models.JSONField(default=list, blank=True)
    resource_visibility_status = models.CharField(max_length=32, default="unknown", db_index=True)
    resource_lifecycle_status = models.CharField(max_length=32, default="unknown")
    last_synced_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = (
            models.Index(fields=("owner", "access_status", "purchase_date")),
            models.Index(fields=("owner", "normalized_title")),
            models.Index(fields=("owner", "resource_format_snapshot")),
        )


class EntitlementOutboxEvent(models.Model):
    STATES = (
        ("pending", "Pending"),
        ("processing", "Processing"),
        ("dispatched", "Dispatched"),
        ("failed", "Failed"),
        ("dead_letter", "Dead letter"),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    event_type = models.CharField(max_length=100, db_index=True)
    schema_version = models.PositiveSmallIntegerField(default=1)
    idempotency_key = models.CharField(max_length=180, unique=True)
    aggregate_reference = models.CharField(max_length=100, db_index=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=20, choices=STATES, default="pending", db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(db_index=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = (models.Index(fields=("status", "available_at")),)
