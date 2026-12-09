import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

USER = settings.AUTH_USER_MODEL


class Base(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


def public_id(prefix):
    return f"{prefix}-" + uuid.uuid4().hex[:18].upper()


def upload_public_id():
    return public_id("UPL")


def asset_public_id():
    return public_id("MED")


UPLOAD_STATUS = (
    ("initialized", "Initialized"),
    ("authorized", "Authorized"),
    ("uploading", "Uploading"),
    ("paused", "Paused"),
    ("completing", "Completing"),
    ("uploaded", "Uploaded"),
    ("validating", "Validating"),
    ("processing", "Processing"),
    ("completed", "Completed"),
    ("failed", "Failed"),
    ("cancelled", "Cancelled"),
    ("expired", "Expired"),
)
ASSET_TYPE = (
    ("document", "Document"),
    ("ebook", "Ebook"),
    ("video", "Video"),
    ("audio", "Audio"),
    ("image", "Image"),
    ("cover", "Cover"),
    ("preview", "Preview"),
    ("caption", "Caption"),
    ("transcript", "Transcript"),
    ("supplementary_file", "Supplementary file"),
    ("generated_document", "Generated document"),
    ("other_configured_type", "Other configured type"),
)
SECURITY_STATUS = (
    ("pending", "Pending"),
    ("scanning", "Scanning"),
    ("clean", "Clean"),
    ("infected", "Infected"),
    ("suspicious", "Suspicious"),
    ("failed", "Failed"),
    ("unavailable", "Unavailable"),
    ("quarantined", "Quarantined"),
)
PROCESSING_STATUS = (
    ("not_required", "Not required"),
    ("pending", "Pending"),
    ("running", "Running"),
    ("completed", "Completed"),
    ("failed", "Failed"),
    ("unsupported", "Unsupported"),
)
LIFECYCLE_STATUS = (
    ("staging", "Staging"),
    ("uploaded", "Uploaded"),
    ("validating", "Validating"),
    ("processing", "Processing"),
    ("ready", "Ready"),
    ("quarantined", "Quarantined"),
    ("rejected", "Rejected"),
    ("archived", "Archived"),
    ("pending_deletion", "Pending deletion"),
    ("deleted", "Deleted"),
)


class UploadSession(Base):
    public_id = models.CharField(max_length=48, unique=True, default=upload_public_id)
    uploader_user = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="media_uploads")
    owner_type = models.CharField(max_length=30, db_index=True)
    owner_reference = models.UUIDField(db_index=True)
    purpose = models.CharField(max_length=80, db_index=True)
    asset_type = models.CharField(max_length=40, choices=ASSET_TYPE)
    original_filename = models.CharField(max_length=255)
    normalized_filename = models.CharField(max_length=255)
    declared_mime_type = models.CharField(max_length=120, blank=True)
    expected_file_size = models.PositiveBigIntegerField()
    expected_checksum = models.CharField(max_length=128, blank=True)
    checksum_algorithm = models.CharField(max_length=20, default="sha256")
    detected_file_size = models.PositiveBigIntegerField(null=True, blank=True)
    detected_mime_type = models.CharField(max_length=120, blank=True)
    storage_provider = models.CharField(max_length=40, default="local")
    storage_upload_reference = models.CharField(max_length=160, blank=True)
    private_staging_key = models.CharField(max_length=500)
    upload_protocol = models.CharField(max_length=40, default="server_chunked")
    chunk_size = models.PositiveIntegerField(default=4 * 1024 * 1024)
    expected_part_count = models.PositiveIntegerField(default=1)
    received_part_count = models.PositiveIntegerField(default=0)
    completed_bytes = models.PositiveBigIntegerField(default=0)
    status = models.CharField(
        max_length=30, choices=UPLOAD_STATUS, default="initialized", db_index=True
    )
    idempotency_key = models.CharField(max_length=100, blank=True)
    expires_at = models.DateTimeField(db_index=True)
    last_activity_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    failure_code = models.CharField(max_length=80, blank=True)
    media_asset = models.ForeignKey("MediaAsset", null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("uploader_user", "idempotency_key"),
                name="media_upload_idempotency_unique",
                condition=~models.Q(idempotency_key=""),
            ),
        )
        indexes = (
            models.Index(fields=("owner_type", "owner_reference", "status")),
            models.Index(fields=("status", "expires_at")),
        )

    def clean(self):
        if self.expected_file_size <= 0:
            raise ValidationError("Upload size must be positive.")
        if self.checksum_algorithm != "sha256":
            raise ValidationError("Only sha256 upload checksums are currently supported.")


class UploadPart(Base):
    upload_session = models.ForeignKey(
        UploadSession, on_delete=models.CASCADE, related_name="parts"
    )
    part_number = models.PositiveIntegerField()
    expected_size = models.PositiveBigIntegerField(null=True, blank=True)
    actual_size = models.PositiveBigIntegerField()
    checksum = models.CharField(max_length=128)
    provider_part_reference = models.CharField(max_length=160, blank=True)
    upload_status = models.CharField(max_length=30, default="received", db_index=True)
    received_at = models.DateTimeField(default=timezone.now)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("upload_session", "part_number"), name="media_upload_part_unique"
            ),
        )


class MediaAsset(Base):
    public_id = models.CharField(max_length=48, unique=True, default=asset_public_id)
    owner_type = models.CharField(max_length=30, db_index=True)
    owner_reference = models.UUIDField(db_index=True)
    uploaded_by_user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    asset_type = models.CharField(max_length=40, choices=ASSET_TYPE, db_index=True)
    original_filename = models.CharField(max_length=255)
    display_filename = models.CharField(max_length=255)
    detected_mime_type = models.CharField(max_length=120)
    file_extension = models.CharField(max_length=20)
    file_size_bytes = models.PositiveBigIntegerField()
    checksum_algorithm = models.CharField(max_length=20, default="sha256")
    checksum_value = models.CharField(max_length=128, db_index=True)
    storage_provider = models.CharField(max_length=40, default="local")
    primary_storage_object_id = models.UUIDField(null=True, blank=True)
    security_status = models.CharField(
        max_length=30, choices=SECURITY_STATUS, default="pending", db_index=True
    )
    processing_status = models.CharField(
        max_length=30, choices=PROCESSING_STATUS, default="pending", db_index=True
    )
    lifecycle_status = models.CharField(
        max_length=30, choices=LIFECYCLE_STATUS, default="validating", db_index=True
    )
    metadata = models.JSONField(default=dict, blank=True)
    quarantined_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (
            models.Index(fields=("owner_type", "owner_reference", "lifecycle_status")),
            models.Index(fields=("asset_type", "security_status", "processing_status")),
        )


class StorageObject(Base):
    media_asset = models.ForeignKey(
        MediaAsset, null=True, blank=True, on_delete=models.CASCADE, related_name="storage_objects"
    )
    storage_provider = models.CharField(max_length=40, default="local", db_index=True)
    bucket_or_container_reference = models.CharField(max_length=160, blank=True)
    private_object_key = models.CharField(max_length=600, unique=True)
    object_role = models.CharField(max_length=40, db_index=True)
    object_version_reference = models.CharField(max_length=160, blank=True)
    size_bytes = models.PositiveBigIntegerField(default=0)
    checksum = models.CharField(max_length=128, blank=True)
    encryption_status = models.CharField(max_length=40, default="provider_default")
    storage_status = models.CharField(max_length=30, default="active", db_index=True)
    last_verified_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("storage_provider", "storage_status")),)


class MediaProfile(Base):
    code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=160)
    media_type = models.CharField(max_length=40, db_index=True)
    processing_configuration = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, default="active", db_index=True)
    version = models.PositiveIntegerField(default=1)


class MediaRendition(Base):
    media_asset = models.ForeignKey(MediaAsset, on_delete=models.CASCADE, related_name="renditions")
    rendition_type = models.CharField(max_length=60, db_index=True)
    profile_code = models.CharField(max_length=100)
    storage_object = models.ForeignKey(
        StorageObject, null=True, blank=True, on_delete=models.SET_NULL
    )
    mime_type = models.CharField(max_length=120, blank=True)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    bitrate = models.PositiveIntegerField(null=True, blank=True)
    codec = models.CharField(max_length=80, blank=True)
    file_size_bytes = models.PositiveBigIntegerField(default=0)
    checksum = models.CharField(max_length=128, blank=True)
    processing_status = models.CharField(max_length=30, default="pending", db_index=True)


class MediaProcessingJob(Base):
    media_asset = models.ForeignKey(
        MediaAsset, on_delete=models.CASCADE, related_name="processing_jobs"
    )
    job_type = models.CharField(max_length=60, db_index=True)
    profile_code = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=30, default="queued", db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    max_attempts = models.PositiveIntegerField(default=3)
    priority = models.IntegerField(default=0)
    correlation_id = models.CharField(max_length=100, blank=True)
    idempotency_key = models.CharField(max_length=120, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=100, blank=True)
    safe_error_summary = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("media_asset", "job_type", "idempotency_key"),
                name="media_job_idempotency_unique",
                condition=~models.Q(idempotency_key=""),
            ),
        )


class MediaScanResult(Base):
    media_asset = models.ForeignKey(
        MediaAsset, on_delete=models.CASCADE, related_name="scan_results"
    )
    scanner_name = models.CharField(max_length=100)
    scanner_version = models.CharField(max_length=100, blank=True)
    scan_type = models.CharField(max_length=40, default="malware")
    status = models.CharField(max_length=30, db_index=True)
    result_code = models.CharField(max_length=80, blank=True)
    detected_threat_category = models.CharField(max_length=100, blank=True)
    scanned_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)


class MediaQuarantineRecord(Base):
    media_asset = models.ForeignKey(
        MediaAsset, on_delete=models.CASCADE, related_name="quarantine_records"
    )
    reason_code = models.CharField(max_length=100)
    security_classification = models.CharField(max_length=60, default="suspicious")
    quarantine_status = models.CharField(max_length=30, default="active", db_index=True)
    detected_at = models.DateTimeField(default=timezone.now)
    quarantined_at = models.DateTimeField(default=timezone.now)
    released_at = models.DateTimeField(null=True, blank=True)
    released_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    resolution_reason = models.TextField(blank=True)
    security_audit_reference = models.CharField(max_length=120, blank=True)


class MediaProviderEvent(Base):
    provider_code = models.CharField(max_length=60, db_index=True)
    provider_event_id = models.CharField(max_length=160)
    event_type = models.CharField(max_length=100, db_index=True)
    asset_reference = models.CharField(max_length=160, blank=True)
    signature_verified = models.BooleanField(default=False)
    event_timestamp = models.DateTimeField(null=True, blank=True)
    processing_status = models.CharField(max_length=30, default="received", db_index=True)
    safe_payload = models.JSONField(default=dict, blank=True)
    received_at = models.DateTimeField(default=timezone.now)
    processed_at = models.DateTimeField(null=True, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("provider_code", "provider_event_id"), name="media_provider_event_unique"
            ),
        )


class MediaAccessAudit(Base):
    actor = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    media_asset = models.ForeignKey(MediaAsset, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=100, db_index=True)
    outcome = models.CharField(max_length=30, db_index=True)
    reason = models.CharField(max_length=200, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)


class MediaEvent(Base):
    event_id = models.UUIDField(default=uuid.uuid4, unique=True)
    event_type = models.CharField(max_length=100, db_index=True)
    media_asset = models.ForeignKey(MediaAsset, null=True, blank=True, on_delete=models.CASCADE)
    upload_session = models.ForeignKey(
        UploadSession, null=True, blank=True, on_delete=models.SET_NULL
    )
    actor = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    payload = models.JSONField(default=dict, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    dispatch_attempts = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=30, default="pending", db_index=True)
