class MediaIntegrationAdapter:
    """Stable integration boundary used by Module 09.

    When Module 10 is installed it evaluates the canonical MediaAsset security,
    processing and lifecycle states. Missing assets or unavailable media modules
    fail closed.
    """

    def verify_asset_ready(self, media_asset_id, owner_reference=None):
        try:
            from apps.media_management.models import MediaAsset, MediaQuarantineRecord
        except Exception:
            return {"ready": False, "reason": "media_management_module_unavailable"}
        asset = MediaAsset.objects.filter(id=media_asset_id).first()
        if not asset:
            return {"ready": False, "reason": "media_asset_not_found"}
        if MediaQuarantineRecord.objects.filter(
            media_asset=asset, quarantine_status="active"
        ).exists():
            return {"ready": False, "reason": "media_asset_quarantined"}
        ready = (
            asset.lifecycle_status == "ready"
            and asset.security_status == "clean"
            and asset.processing_status in {"completed", "not_required"}
            and asset.deleted_at is None
        )
        return {
            "ready": ready,
            "reason": "ready" if ready else "media_asset_not_ready",
            "security_status": asset.security_status,
            "processing_status": asset.processing_status,
            "lifecycle_status": asset.lifecycle_status,
        }

    def get_safe_asset_metadata(self, media_asset_id):
        from apps.media_management.models import MediaAsset

        asset = MediaAsset.objects.filter(id=media_asset_id).first()
        if not asset:
            return None
        return {
            "id": str(asset.id),
            "public_id": asset.public_id,
            "asset_type": asset.asset_type,
            "detected_mime_type": asset.detected_mime_type,
            "file_size_bytes": asset.file_size_bytes,
            "security_status": asset.security_status,
            "processing_status": asset.processing_status,
            "lifecycle_status": asset.lifecycle_status,
        }
