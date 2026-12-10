from urllib.parse import quote, urlsplit

from django.conf import settings
from django.db import transaction
from django.utils.html import strip_tags

from apps.common.exceptions import DomainError
from apps.sharing_embedding.integrations.audit import SharingAudit
from apps.sharing_embedding.integrations.resources import ShareResourceIntegration
from apps.sharing_embedding.models import (
    SHARE_CHANNELS,
    ShareConfiguration,
    ShareConfigurationEvent,
)


class ShareConfigurationService:
    def __init__(self, *, resources=None, audit=None):
        self.resources = resources or ShareResourceIntegration()
        self.audit = audit or SharingAudit()

    def get_or_create(self, resource_id, *, actor=None):
        resource, metadata = self.resources.public_resource(resource_id)
        if resource is None:
            raise DomainError("Resource was not found.", code="NOT_FOUND", status_code=404)
        eligible = metadata is not None
        config, created = ShareConfiguration.objects.get_or_create(
            resource_id=resource_id,
            defaults={
                "share_enabled": eligible,
                "public_metadata_enabled": eligible,
                "social_preview_enabled": eligible,
                "allowed_share_channels": list(SHARE_CHANNELS),
                "created_by": actor,
                "updated_by": actor,
            },
        )
        return resource, config, metadata, created

    def public_data(self, resource_id):
        resource, config, metadata, _ = self.get_or_create(resource_id)
        if (
            metadata is None
            or not config.share_enabled
            or not config.public_metadata_enabled
            or config.administratively_disabled
        ):
            raise DomainError("Public sharing is unavailable.", code="RESOURCE_NOT_PUBLIC", status_code=404)
        canonical = self.canonical_url(resource.slug)
        title = self._plain(config.default_share_title or metadata["title"], 100)
        description = self._plain(
            config.default_share_description or metadata["description"], 240
        )
        return {
            "resource_id": metadata["resource_id"],
            "resource_public_id": metadata["resource_public_id"],
            "title": title,
            "description": description,
            "resource_type": metadata["resource_type"],
            "creator_display_name": self._plain(metadata["creator_display_name"], 160),
            "canonical_url": canonical,
            "share_channels": config.allowed_share_channels,
            "preview_enabled": config.public_preview_enabled,
        }

    def social_metadata(self, resource_id):
        data = self.public_data(resource_id)
        _, config, _, _ = self.get_or_create(resource_id)
        if not config.social_preview_enabled:
            raise DomainError("Social preview is unavailable.", code="SOCIAL_PREVIEW_DISABLED", status_code=404)
        image_url = self._fallback_image()
        metadata = {
            "og:title": data["title"],
            "og:description": data["description"],
            "og:url": data["canonical_url"],
            "og:type": "website",
            "twitter:card": "summary_large_image" if image_url else "summary",
            "twitter:title": data["title"],
            "twitter:description": data["description"],
        }
        if image_url:
            metadata["og:image"] = image_url
            metadata["twitter:image"] = image_url
        return metadata

    def canonical_url(self, slug):
        base = str(
            getattr(settings, "SHARING_PUBLIC_BASE_URL", "")
            or getattr(settings, "FRONTEND_BASE_URL", "")
        ).strip()
        parsed = urlsplit(base)
        try:
            port = parsed.port
        except ValueError as exc:
            raise DomainError(
                "Public sharing URL configuration is invalid.",
                code="SHARING_BASE_URL_INVALID",
                status_code=503,
            ) from exc
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or (port is not None and not 1 <= port <= 65535)
            or (getattr(settings, "ENVIRONMENT", "") == "production" and parsed.scheme != "https")
        ):
            raise DomainError(
                "Public sharing URL configuration is invalid.",
                code="SHARING_BASE_URL_INVALID",
                status_code=503,
            )
        return f"{base.rstrip('/')}/resources/{quote(slug, safe='-')}"

    def update(self, *, resource_id, actor, data, reason=""):
        resource, config, metadata, _ = self.get_or_create(resource_id, actor=actor)
        allowed = {
            "share_enabled",
            "public_metadata_enabled",
            "public_preview_enabled",
            "social_preview_enabled",
            "default_share_title",
            "default_share_description",
            "allowed_share_channels",
        }
        unknown = set(data) - allowed
        if unknown:
            raise DomainError("Unsupported sharing configuration field.", code="INVALID_SHARE_FIELD")
        if data.get("default_share_image_reference") not in (None, ""):
            raise DomainError(
                "A public image delivery contract is not configured.",
                code="SHARE_IMAGE_DELIVERY_UNAVAILABLE",
                status_code=409,
            )
        if data.get("share_enabled") is True and metadata is None:
            raise DomainError(
                "Only currently public resources can be shared.",
                code="RESOURCE_NOT_PUBLIC",
                status_code=409,
            )
        with transaction.atomic():
            config = ShareConfiguration.objects.select_for_update().get(pk=config.pk)
            previous = self._snapshot(config)
            if config.administratively_disabled and data.get("share_enabled") is True:
                raise DomainError(
                    "Sharing is administratively restricted.",
                    code="SHARING_ADMIN_RESTRICTED",
                    status_code=403,
                )
            for key, value in data.items():
                if key == "default_share_title":
                    value = self._plain(value, 100)
                elif key == "default_share_description":
                    value = self._plain(value, 240)
                elif key == "allowed_share_channels" and (
                    not isinstance(value, list)
                    or any(item not in SHARE_CHANNELS for item in value)
                    or len(value) != len(set(value))
                ):
                    raise DomainError(
                        "Share channels are invalid.",
                        code="SHARE_CHANNELS_INVALID",
                    )
                setattr(config, key, value)
            config.updated_by = actor
            config.save()
            after = self._snapshot(config)
            ShareConfigurationEvent.objects.create(
                resource_id=resource_id,
                actor=actor,
                event_type="share.configuration.updated",
                previous_configuration=previous,
                new_configuration=after,
                reason=reason[:300],
            )
            self.audit.record(
                action="sharing.configuration.updated",
                user=actor,
                object_type="share_configuration",
                object_id=config.pk,
                metadata={"resource_id": str(resource_id), "changed_fields": sorted(data)},
            )
        return config

    def admin_set(self, *, resource_id, actor, enabled, reason):
        if not reason.strip():
            raise DomainError("A reason is required.", code="REASON_REQUIRED")
        _, config, metadata, _ = self.get_or_create(resource_id, actor=actor)
        if enabled and metadata is None:
            raise DomainError(
                "Restricted resources cannot be restored to public sharing.",
                code="RESOURCE_NOT_PUBLIC",
                status_code=409,
            )
        with transaction.atomic():
            config = ShareConfiguration.objects.select_for_update().get(pk=config.pk)
            previous = self._snapshot(config)
            if enabled:
                config.administratively_disabled = False
                config.administrative_reason = ""
                if config.administrative_previous_share_enabled is not None:
                    config.share_enabled = config.administrative_previous_share_enabled
                config.administrative_previous_share_enabled = None
            else:
                config.administrative_previous_share_enabled = config.share_enabled
                config.administratively_disabled = True
                config.administrative_reason = reason.strip()[:300]
                config.share_enabled = False
            config.updated_by = actor
            config.save()
            ShareConfigurationEvent.objects.create(
                resource_id=resource_id,
                actor=actor,
                event_type="share.admin_enabled" if enabled else "share.admin_disabled",
                previous_configuration=previous,
                new_configuration=self._snapshot(config),
                reason=reason.strip()[:300],
            )
            self.audit.record(
                action="sharing.admin_enabled" if enabled else "sharing.admin_disabled",
                user=actor,
                object_type="share_configuration",
                object_id=config.pk,
                metadata={"reason": reason.strip()[:300]},
            )
        return config

    @staticmethod
    def _snapshot(config):
        return {
            "share_enabled": config.share_enabled,
            "public_metadata_enabled": config.public_metadata_enabled,
            "public_preview_enabled": config.public_preview_enabled,
            "social_preview_enabled": config.social_preview_enabled,
            "default_share_title": config.default_share_title,
            "default_share_description": config.default_share_description,
            "allowed_share_channels": list(config.allowed_share_channels),
            "administratively_disabled": config.administratively_disabled,
        }

    @staticmethod
    def _plain(value, maximum):
        return " ".join(strip_tags(str(value or "")).split())[:maximum]

    @staticmethod
    def _fallback_image():
        value = str(getattr(settings, "SHARING_FALLBACK_IMAGE_URL", "") or "").strip()
        if not value:
            return ""
        parsed = urlsplit(value)
        try:
            port = parsed.port
        except ValueError:
            return ""
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or (port is not None and not 1 <= port <= 65535)
        ):
            return ""
        return value
