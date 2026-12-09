import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.media_management.models import MediaAsset, MediaProcessingJob, UploadSession
from apps.media_management.services import ProcessingService, ScanningService, StorageService


@shared_task(bind=True, max_retries=3)
def scan_media_asset_task(self, asset_id):
    asset = MediaAsset.objects.filter(id=asset_id).first()
    if not asset:
        return {"missing": True}
    ScanningService().scan_asset(asset)
    asset.refresh_from_db()
    if asset.security_status == "clean":
        ProcessingService().process_asset(asset)
        asset.refresh_from_db()
    return {"asset_id": asset_id, "security_status": asset.security_status}


@shared_task(bind=True, max_retries=2)
def process_media_asset_task(self, asset_id):
    asset = MediaAsset.objects.filter(id=asset_id).first()
    if not asset:
        return {"missing": True}
    ProcessingService().process_asset(asset)
    return {"asset_id": asset_id, "processing_status": asset.processing_status}


@shared_task
def cleanup_expired_uploads_task():
    now = timezone.now()
    expired = UploadSession.objects.filter(expires_at__lt=now).exclude(
        status__in=("completed", "cancelled", "expired")
    )
    count = 0
    for session in expired.iterator():
        try:
            StorageService().adapter(session.storage_provider).abort_upload(
                session.private_staging_key, upload_id=session.storage_upload_reference
            )
        except Exception:
            logging.getLogger(__name__).warning(
                "Failed to abort expired media upload",
                extra={"upload_session_id": str(session.id)},
            )
        session.status = "expired"
        session.save(update_fields=("status", "updated_at"))
        count += 1
    return {"expired_uploads": count}


@shared_task
def reconcile_media_processing_jobs_task():
    stale = MediaProcessingJob.objects.filter(
        state="running", started_at__lt=timezone.now() - timedelta(minutes=30)
    )
    count = stale.update(
        state="failed", error_code="worker_timeout", safe_error_summary="Processing job timed out."
    )
    stale_scans = MediaAsset.objects.filter(
        security_status="scanning", updated_at__lt=timezone.now() - timedelta(minutes=30)
    ).update(security_status="failed")
    return {"stale_jobs_failed": count, "stale_scans_failed": stale_scans}
