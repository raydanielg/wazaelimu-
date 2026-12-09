from .base import VideoProcessingAdapter


class ManagedVideoProviderAdapter(VideoProcessingAdapter):
    """Provider-neutral managed video service boundary.

    No managed video provider is configured in this repository. Real ingestion,
    webhook mapping, playback metadata and deletion behavior require provider
    certification before use.
    """

    provider_code = "managed_provider"

    def probe(self, storage_adapter, object_key):
        return {"available": False, "reason": "managed_video_provider_not_configured"}

    def process(self, asset, profile):
        return {"status": "unavailable", "reason": "managed_video_provider_not_configured"}
