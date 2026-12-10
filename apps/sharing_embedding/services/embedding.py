from django.core.exceptions import ValidationError
from django.db import transaction

from apps.common.exceptions import DomainError
from apps.reader_player.integrations.resources import ResourceConsumptionIntegration
from apps.resources.models import Resource
from apps.sharing_embedding.integrations.audit import SharingAudit
from apps.sharing_embedding.models import (
    EMBED_CONTENT_MODES,
    EMBED_MODES,
    EmbedAllowedDomain,
    EmbedConfiguration,
    EmbedConfigurationEvent,
    EmbedSecurityEvent,
)
from apps.sharing_embedding.services.domains import normalize_domain, normalize_origin


class EmbedConfigurationService:
    def __init__(self, *, audit=None):
        self.audit = audit or SharingAudit()

    def get_or_create(self, resource_id, *, actor=None):
        if not Resource.objects.filter(pk=resource_id).exists():
            raise DomainError("Resource was not found.", code="NOT_FOUND", status_code=404)
        return EmbedConfiguration.objects.get_or_create(
            resource_id=resource_id,
            defaults={"created_by": actor, "updated_by": actor},
        )[0]

    def update(self, *, resource_id, actor, data, reason=""):
        config = self.get_or_create(resource_id, actor=actor)
        allowed = {
            "enabled",
            "embed_mode",
            "domain_content_mode",
            "allow_public_preview",
            "require_authentication",
            "allow_full_content",
        }
        if set(data) - allowed:
            raise DomainError("Unsupported embed configuration field.", code="INVALID_EMBED_FIELD")
        previous = self._snapshot(config)
        with transaction.atomic():
            config = EmbedConfiguration.objects.select_for_update().get(pk=config.pk)
            for key, value in data.items():
                setattr(config, key, value)
            self._validate(config)
            config.updated_by = actor
            config.save()
            EmbedConfigurationEvent.objects.create(
                resource_id=resource_id,
                actor=actor,
                event_type="embed.configuration.updated",
                previous_configuration=previous,
                new_configuration=self._snapshot(config),
                reason=reason[:300],
            )
            self.audit.record(
                action="embedding.configuration.updated",
                user=actor,
                object_type="embed_configuration",
                object_id=config.pk,
                metadata={"resource_id": str(resource_id), "changed_fields": sorted(data)},
            )
        return config

    def add_domain(self, *, config, actor, domain):
        normalized = normalize_domain(domain)
        allowed, created = EmbedAllowedDomain.objects.get_or_create(
            configuration=config,
            normalized_domain=normalized,
            defaults={
                "domain": normalized,
                "status": "active",
                "verification_status": "unverified",
                "created_by": actor,
            },
        )
        if not created:
            if allowed.status != "active":
                allowed.status = "active"
                allowed.save(update_fields=("status", "updated_at"))
            else:
                return allowed
        self.audit.record(
            action="embedding.domain.added",
            user=actor,
            object_type="embed_domain",
            object_id=allowed.pk,
            metadata={
                "resource_id": str(config.resource_id),
                "domain": normalized,
                "verification_status": "unverified",
            },
        )
        return allowed

    def disable_domain(self, *, config, domain_id, actor):
        domain = EmbedAllowedDomain.objects.filter(
            configuration=config, pk=domain_id
        ).first()
        if domain is None:
            raise DomainError("Embed domain was not found.", code="NOT_FOUND", status_code=404)
        if domain.status != "disabled":
            domain.status = "disabled"
            domain.save(update_fields=("status", "updated_at"))
            self.audit.record(
                action="embedding.domain.disabled",
                user=actor,
                object_type="embed_domain",
                object_id=domain.pk,
                metadata={"resource_id": str(config.resource_id), "domain": domain.normalized_domain},
            )
        return domain

    def admin_set(self, *, resource_id, actor, enabled, reason):
        if not reason.strip():
            raise DomainError("A reason is required.", code="REASON_REQUIRED")
        config = self.get_or_create(resource_id, actor=actor)
        with transaction.atomic():
            config = EmbedConfiguration.objects.select_for_update().get(pk=config.pk)
            previous = self._snapshot(config)
            if enabled:
                config.administratively_disabled = False
                config.administrative_reason = ""
                config.enabled = bool(config.administrative_previous_enabled)
                config.embed_mode = config.administrative_previous_mode or "disabled"
                config.domain_content_mode = config.administrative_previous_domain_mode
                config.administrative_previous_enabled = None
                config.administrative_previous_mode = ""
                config.administrative_previous_domain_mode = ""
                self._validate(config)
            else:
                config.administrative_previous_enabled = config.enabled
                config.administrative_previous_mode = config.embed_mode
                config.administrative_previous_domain_mode = config.domain_content_mode
                config.administratively_disabled = True
                config.administrative_reason = reason.strip()[:300]
                config.enabled = False
                config.embed_mode = "disabled"
                config.domain_content_mode = ""
            config.updated_by = actor
            config.save()
            EmbedConfigurationEvent.objects.create(
                resource_id=resource_id,
                actor=actor,
                event_type="embed.admin_enabled" if enabled else "embed.admin_disabled",
                previous_configuration=previous,
                new_configuration=self._snapshot(config),
                reason=reason.strip()[:300],
            )
            self.audit.record(
                action="embedding.admin_enabled" if enabled else "embedding.admin_disabled",
                user=actor,
                object_type="embed_configuration",
                object_id=config.pk,
                metadata={"reason": reason.strip()[:300]},
            )
        return config

    @staticmethod
    def _validate(config):
        if config.embed_mode not in {choice[0] for choice in EMBED_MODES}:
            raise DomainError("Embed mode is invalid.", code="EMBED_MODE_INVALID")
        if config.enabled and config.embed_mode == "disabled":
            raise DomainError("Enabled embeds need an active mode.", code="EMBED_MODE_INVALID")
        if config.administratively_disabled and config.enabled:
            raise DomainError(
                "Embedding is administratively restricted.", code="EMBED_ADMIN_RESTRICTED"
            )
        if config.embed_mode == "disabled":
            config.enabled = False
        if config.embed_mode == "metadata_card":
            config.require_authentication = False
            config.allow_full_content = False
            config.allow_public_preview = False
            config.domain_content_mode = ""
        elif config.embed_mode == "public_preview":
            config.require_authentication = False
            config.allow_full_content = False
            config.allow_public_preview = True
            config.domain_content_mode = ""
        elif config.embed_mode == "paid_authenticated":
            config.require_authentication = True
            config.allow_full_content = True
            config.allow_public_preview = False
            config.domain_content_mode = ""
        elif config.embed_mode == "domain_restricted":
            if config.domain_content_mode not in EMBED_CONTENT_MODES:
                raise DomainError(
                    "Domain-restricted embeds require a content mode.",
                    code="DOMAIN_CONTENT_MODE_REQUIRED",
                )
            if not config.allowed_domains.filter(status="active").exists():
                raise DomainError(
                    "Add an allowed domain before enabling domain restrictions.",
                    code="EMBED_DOMAIN_REQUIRED",
                )
            if config.domain_content_mode == "paid_authenticated":
                config.require_authentication = True
                config.allow_full_content = True
            else:
                config.require_authentication = False
                config.allow_full_content = False
                config.allow_public_preview = config.domain_content_mode == "public_preview"

    @staticmethod
    def _snapshot(config):
        return {
            "enabled": config.enabled,
            "embed_mode": config.embed_mode,
            "domain_content_mode": config.domain_content_mode,
            "allow_public_preview": config.allow_public_preview,
            "require_authentication": config.require_authentication,
            "allow_full_content": config.allow_full_content,
            "administratively_disabled": config.administratively_disabled,
        }


class EmbedPolicyService:
    def __init__(self, *, configs=None, resources=None):
        self.configs = configs or EmbedConfigurationService()
        self.resources = resources or ResourceConsumptionIntegration()

    def evaluate(self, *, resource_id, user=None, origin=""):
        resource, metadata = self._public_metadata(resource_id)
        if resource is None or metadata is None:
            return self._deny(resource_id, None, "RESOURCE_NOT_PUBLIC")
        config = self.configs.get_or_create(resource_id)
        if not config.enabled or config.administratively_disabled:
            return self._deny(resource_id, config, "EMBED_DISABLED")
        try:
            normalized_origin = normalize_origin(origin)
        except ValidationError:
            return self._deny(resource_id, config, "DOMAIN_NOT_ALLOWED")

        mode = config.embed_mode
        if mode == "domain_restricted":
            allowed = config.allowed_domains.filter(
                status="active", normalized_domain=normalized_origin
            ).exists()
            if not normalized_origin or not allowed:
                return self._deny(resource_id, config, "DOMAIN_NOT_ALLOWED", origin=normalized_origin)
            mode = config.domain_content_mode

        if mode == "metadata_card":
            return {
                "allowed": True,
                "reason_code": "",
                "embed_mode": "metadata_card",
                "configuration_id": str(config.pk),
                "resource_id": str(resource_id),
                "resource_version_id": str(resource.current_published_version_id),
                "preview_only": True,
                "requires_authentication": False,
                "requires_entitlement": False,
                "authorization_expiry": None,
                "origin_domain": normalized_origin,
            }
        if mode == "public_preview":
            return self._deny(resource_id, config, "PREVIEW_NOT_AVAILABLE", origin=normalized_origin)
        if mode != "paid_authenticated":
            return self._deny(resource_id, config, "EMBED_DISABLED", origin=normalized_origin)
        if not getattr(user, "is_authenticated", False):
            return self._deny(resource_id, config, "AUTHENTICATION_REQUIRED", origin=normalized_origin)

        reader, reader_error = self.resources.reader_asset(
            resource_id=resource_id, version_id=resource.current_published_version_id
        )
        if not reader_error:
            from apps.reader_player.services.reader import ReaderSessionService

            try:
                ReaderSessionService().configuration(
                    user=user,
                    resource_id=resource_id,
                    resource_version_id=resource.current_published_version_id,
                )
            except DomainError:
                return self._deny(resource_id, config, "ENTITLEMENT_REQUIRED", origin=normalized_origin)
            return {
                "allowed": True,
                "reason_code": "",
                "embed_mode": "paid_authenticated",
                "configuration_id": str(config.pk),
                "resource_id": str(resource_id),
                "resource_version_id": str(resource.current_published_version_id),
                "preview_only": False,
                "requires_authentication": True,
                "requires_entitlement": True,
                "authorization_expiry": None,
                "origin_domain": normalized_origin,
                "session_type": "reader",
            }
        return self._deny(resource_id, config, "PLAYER_UNAVAILABLE", origin=normalized_origin)

    def _public_metadata(self, resource_id):
        from apps.sharing_embedding.integrations.resources import ShareResourceIntegration

        return ShareResourceIntegration().public_resource(resource_id)

    @staticmethod
    def _deny(resource_id, config, reason, origin=""):
        EmbedSecurityEvent.objects.create(
            resource_id=resource_id,
            configuration_id=config.pk if config else None,
            event_type="embed.session_denied",
            reason_code=reason,
            origin_domain=str(origin)[:253],
        )
        return {
            "allowed": False,
            "reason_code": reason,
            "embed_mode": config.embed_mode if config else "disabled",
            "resource_id": str(resource_id),
            "preview_only": False,
            "requires_authentication": True,
            "requires_entitlement": True,
            "authorization_expiry": None,
            "origin_domain": str(origin)[:253],
        }


class EmbedDomainPolicy:
    def validate(self, origin):
        return normalize_origin(origin)
