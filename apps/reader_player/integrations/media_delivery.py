from apps.media_management.adapters.video.managed_provider import (
    ManagedVideoProviderAdapter,
)
from apps.media_management.services import MediaDeliveryService


class DocumentDeliveryIntegration:
    def issue_read_delivery(self, *, user, asset, resource_id, resource_version_id):
        return MediaDeliveryService().issue_access(
            user,
            asset,
            role="read",
            resource_id=resource_id,
            resource_version_id=resource_version_id,
        )


class VideoPlaybackIntegration:
    """Fail-closed adapter; Module 10 has no operational playback provider today."""

    def capability(self, asset):
        provider = ManagedVideoProviderAdapter()
        ready_rendition = asset.renditions.filter(
            rendition_type__in=("hls_manifest", "adaptive_stream"),
            processing_status="ready",
            storage_object__storage_status="active",
        ).exists()
        return {
            "available": bool(provider.health_check() and ready_rendition),
            "provider": provider.provider_code if provider.health_check() else "",
            "reason_code": "VIDEO_PLAYBACK_PROVIDER_UNAVAILABLE",
        }

    def create_session(self, *, user, asset, resource_id, resource_version_id):
        capability = self.capability(asset)
        if not capability["available"]:
            return None, capability["reason_code"]
        # No provider session contract is configured. Never fabricate a playback URL.
        return None, "VIDEO_PLAYBACK_PROVIDER_UNAVAILABLE"
