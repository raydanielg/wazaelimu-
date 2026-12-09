from django.contrib import admin

from apps.media_management.models import (
    MediaAccessAudit,
    MediaAsset,
    MediaProcessingJob,
    MediaProfile,
    MediaQuarantineRecord,
    MediaRendition,
    MediaScanResult,
    StorageObject,
    UploadPart,
    UploadSession,
)


@admin.register(UploadSession)
class UploadSessionAdmin(admin.ModelAdmin):
    list_display = (
        "public_id",
        "uploader_user",
        "asset_type",
        "status",
        "completed_bytes",
        "expires_at",
    )
    list_filter = ("status", "asset_type", "storage_provider")
    search_fields = ("public_id", "original_filename", "uploader_user__email")
    readonly_fields = ("private_staging_key", "created_at", "updated_at")


@admin.register(UploadPart)
class UploadPartAdmin(admin.ModelAdmin):
    list_display = ("upload_session", "part_number", "actual_size", "upload_status", "verified_at")
    list_filter = ("upload_status",)


class StorageObjectInline(admin.TabularInline):
    model = StorageObject
    extra = 0
    readonly_fields = ("private_object_key",)


@admin.register(MediaAsset)
class MediaAssetAdmin(admin.ModelAdmin):
    list_display = (
        "public_id",
        "asset_type",
        "security_status",
        "processing_status",
        "lifecycle_status",
        "file_size_bytes",
    )
    list_filter = ("asset_type", "security_status", "processing_status", "lifecycle_status")
    search_fields = ("public_id", "original_filename", "checksum_value")
    readonly_fields = ("primary_storage_object_id", "created_at", "updated_at")
    inlines = (StorageObjectInline,)


@admin.register(MediaRendition)
class MediaRenditionAdmin(admin.ModelAdmin):
    list_display = (
        "media_asset",
        "rendition_type",
        "profile_code",
        "processing_status",
        "file_size_bytes",
    )
    list_filter = ("rendition_type", "processing_status")


@admin.register(MediaProcessingJob)
class MediaProcessingJobAdmin(admin.ModelAdmin):
    list_display = ("media_asset", "job_type", "state", "attempts", "error_code")
    list_filter = ("state", "job_type")


@admin.register(MediaScanResult)
class MediaScanResultAdmin(admin.ModelAdmin):
    list_display = ("media_asset", "scanner_name", "status", "result_code", "completed_at")
    list_filter = ("status", "scanner_name")


@admin.register(MediaQuarantineRecord)
class MediaQuarantineAdmin(admin.ModelAdmin):
    list_display = (
        "media_asset",
        "reason_code",
        "security_classification",
        "quarantine_status",
        "quarantined_at",
    )
    list_filter = ("quarantine_status", "security_classification")


@admin.register(MediaProfile)
class MediaProfileAdmin(admin.ModelAdmin):
    list_display = ("code", "media_type", "status", "version")
    list_filter = ("media_type", "status")


@admin.register(MediaAccessAudit)
class MediaAccessAuditAdmin(admin.ModelAdmin):
    list_display = ("actor", "media_asset", "action", "outcome", "created_at")
    list_filter = ("action", "outcome")
