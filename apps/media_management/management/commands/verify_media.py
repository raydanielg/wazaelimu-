from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.access_control.models import Permission
from apps.media_management.bootstrap import PERMISSIONS
from apps.media_management.models import (
    MediaAsset,
    MediaQuarantineRecord,
    StorageObject,
    UploadSession,
)


class Command(BaseCommand):
    def handle(self, *args, **options):
        missing_permissions = [
            p for p in PERMISSIONS if not Permission.objects.filter(code=p, is_active=True).exists()
        ]
        missing_objects = 0
        for asset in MediaAsset.objects.exclude(lifecycle_status="deleted").iterator():
            if (
                not asset.primary_storage_object_id
                or not StorageObject.objects.filter(id=asset.primary_storage_object_id).exists()
            ):
                missing_objects += 1
        active_quarantine_mismatch = (
            MediaQuarantineRecord.objects.filter(quarantine_status="active")
            .exclude(media_asset__lifecycle_status="quarantined")
            .count()
        )
        expired_open = (
            UploadSession.objects.filter(expires_at__lt=timezone.now())
            .exclude(status__in=("completed", "cancelled", "expired"))
            .count()
        )
        report = {
            "missing_permissions": missing_permissions,
            "assets_with_missing_primary_objects": missing_objects,
            "quarantine_state_mismatch": active_quarantine_mismatch,
            "expired_open_upload_sessions": expired_open,
            "assets": MediaAsset.objects.count(),
        }
        self.stdout.write(str(report))
        if missing_permissions or missing_objects or active_quarantine_mismatch:
            raise CommandError("media verification failed")
        self.stdout.write(self.style.SUCCESS("Media verification passed."))
