from .base import VideoProcessingAdapter


class FFmpegVideoProcessingAdapter(VideoProcessingAdapter):
    """Controlled FFmpeg/HLS integration boundary.

    This adapter is intentionally non-operational until worker isolation,
    command templates, resource quotas, output validation and provider-specific
    infrastructure are configured. It must never execute user-supplied commands.
    """

    provider_code = "ffmpeg"

    def probe(self, storage_adapter, object_key):
        return {"available": False, "reason": "ffmpeg_worker_not_configured"}

    def process(self, asset, profile):
        return {"status": "unavailable", "reason": "ffmpeg_worker_not_configured"}
