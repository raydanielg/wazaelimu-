from django.db.models import Q

from apps.media_management.models import MediaAsset
from apps.moderation.models import TakedownCase
from apps.resources.models import Resource, ResourceMediaReference, ResourceVersion


class ResourceConsumptionIntegration:
    def content_asset(self, *, resource_id, version_id, content_type):
        resource = Resource.objects.select_related(
            "resource_type", "current_published_version"
        ).filter(pk=resource_id).first()
        version = ResourceVersion.objects.filter(
            pk=version_id, resource_id=resource_id
        ).first()
        if (
            resource is None
            or version is None
            or resource.lifecycle_status != "published"
            or resource.visibility_status != "public"
            or version.version_status not in {"published", "superseded"}
        ):
            return None, "RESOURCE_NOT_AVAILABLE"
        restriction = TakedownCase.objects.filter(
            resource_id=resource_id, restriction_status="restricted"
        ).filter(Q(resource_version_id__isnull=True) | Q(resource_version_id=version_id))
        if restriction.exists():
            return None, "RESOURCE_RESTRICTED"
        reference = (
            ResourceMediaReference.objects.filter(
                resource_version=version, media_role="original_content"
            )
            .order_by("display_order")
            .first()
        )
        if reference is None:
            return None, "RESOURCE_CONTENT_MISSING"
        asset = MediaAsset.objects.filter(
            pk=reference.media_asset_id,
            lifecycle_status="ready",
            security_status="clean",
            deleted_at__isnull=True,
        ).first()
        if asset is None:
            return None, "MEDIA_NOT_READY"
        return asset, ""

    def reader_asset(self, *, resource_id, version_id):
        asset, error = self.content_asset(
            resource_id=resource_id, version_id=version_id, content_type="ebook"
        )
        if error:
            return None, error
        if (
            asset.asset_type != "ebook"
            or asset.file_extension.lower() != "pdf"
            or asset.detected_mime_type.lower() != "application/pdf"
            or asset.processing_status != "completed"
        ):
            return None, "READER_FORMAT_UNSUPPORTED"
        try:
            page_count = int(asset.metadata.get("page_count", 0))
        except (TypeError, ValueError):
            page_count = 0
        if page_count < 1:
            return None, "READER_METADATA_UNAVAILABLE"
        return {"asset": asset, "page_count": page_count}, ""

    def video_asset(self, *, resource_id, version_id):
        asset, error = self.content_asset(
            resource_id=resource_id, version_id=version_id, content_type="video"
        )
        if error:
            return None, error
        if asset.asset_type != "video" or asset.file_extension.lower() != "mp4":
            return None, "PLAYER_FORMAT_UNSUPPORTED"
        return asset, ""
