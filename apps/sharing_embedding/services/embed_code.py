from html import escape
from urllib.parse import urlsplit

from django.conf import settings

from apps.common.exceptions import DomainError
from apps.sharing_embedding.models import EmbedConfiguration


class EmbedCodeService:
    def generate(self, *, resource_id, title, request=None):
        config = EmbedConfiguration.objects.filter(resource_id=resource_id).first()
        if not config or not config.enabled or config.administratively_disabled:
            raise DomainError("Embedding is disabled.", code="EMBED_DISABLED", status_code=409)
        effective_mode = (
            config.domain_content_mode
            if config.embed_mode == "domain_restricted"
            else config.embed_mode
        )
        if effective_mode != "metadata_card":
            raise DomainError(
                "An operational public embed runtime is not available for this mode.",
                code="EMBED_RUNTIME_UNAVAILABLE",
                status_code=409,
            )
        base = str(getattr(settings, "SHARING_EMBED_BASE_URL", "") or "").strip()
        if not base:
            if not request or getattr(settings, "ENVIRONMENT", "") == "production":
                raise DomainError(
                    "Embed base URL is not configured.",
                    code="EMBED_BASE_URL_INVALID",
                    status_code=503,
                )
            base = request.build_absolute_uri("/").rstrip("/")
        parsed = urlsplit(base)
        try:
            port = parsed.port
        except ValueError as exc:
            raise DomainError(
                "Embed base URL is invalid.",
                code="EMBED_BASE_URL_INVALID",
                status_code=503,
            ) from exc
        if (
            parsed.scheme not in {"https", "http"}
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or (port is not None and not 1 <= port <= 65535)
            or (getattr(settings, "ENVIRONMENT", "") == "production" and parsed.scheme != "https")
        ):
            raise DomainError("Embed base URL is invalid.", code="EMBED_BASE_URL_INVALID", status_code=503)
        url = f"{base.rstrip('/')}/api/v1/embed/resources/{resource_id}/frame/"
        safe_title = escape("Waza Elimu: " + " ".join(str(title).split())[:100], quote=True)
        code = (
            '<iframe src="' + escape(url, quote=True)
            + '" width="100%" height="260" loading="lazy" '
            + 'referrerpolicy="no-referrer" sandbox="allow-same-origin" '
            + 'title="' + safe_title + '" style="border:0;max-width:100%"></iframe>'
        )
        return {"embed_url": url, "iframe_code": code, "mode": effective_mode}
