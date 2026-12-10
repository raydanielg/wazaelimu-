from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.reader_player.services.reader import ReaderSessionService
from apps.sharing_embedding.models import EmbedRuntimeSession, EmbedSecurityEvent
from apps.sharing_embedding.services.domains import normalize_origin
from apps.sharing_embedding.services.embedding import EmbedPolicyService
from apps.sharing_embedding.services.events import emit_share_event
from apps.sharing_embedding.services.sharing import ShareConfigurationService


class EmbedRuntimeService:
    def __init__(self, *, policy=None, reader=None):
        self.policy = policy or EmbedPolicyService()
        self.reader = reader or ReaderSessionService()

    def configuration(self, *, resource_id, user=None, origin=""):
        decision = self.policy.evaluate(resource_id=resource_id, user=user, origin=origin)
        if not decision["allowed"]:
            raise DomainError(
                "This embed is not available.",
                code=decision["reason_code"],
                status_code=403,
            )
        if decision["embed_mode"] == "metadata_card":
            data = ShareConfigurationService().resources.public_resource(resource_id)[1]
            return {
                "mode": "metadata_card",
                "resource_id": str(resource_id),
                "title": data["title"],
                "description": data["description"],
                "creator_display_name": data["creator_display_name"],
                "canonical_url": ShareConfigurationService().canonical_url(data["slug"]),
            }
        return {
            "mode": decision["embed_mode"],
            "resource_id": str(resource_id),
            "requires_authentication": decision["requires_authentication"],
            "requires_entitlement": decision["requires_entitlement"],
        }

    def start(self, *, resource_id, user, origin=""):
        decision = self.policy.evaluate(resource_id=resource_id, user=user, origin=origin)
        if not decision["allowed"]:
            raise DomainError(
                "Embed access is not authorized.",
                code=decision["reason_code"],
                status_code=403,
            )
        if decision["embed_mode"] != "paid_authenticated" or decision.get("session_type") != "reader":
            raise DomainError(
                "A protected runtime session is not available for this embed mode.",
                code="EMBED_RUNTIME_UNAVAILABLE",
                status_code=409,
            )
        normalized_origin = normalize_origin(origin)
        version_id = decision.get("resource_version_id")
        if version_id is None:
            from apps.resources.models import Resource

            version_id = Resource.objects.values_list(
                "current_published_version_id", flat=True
            ).get(pk=resource_id)
        with transaction.atomic():
            reader_session, progress, page_count, delivery = self.reader.start(
                user=user,
                resource_id=resource_id,
                resource_version_id=version_id,
                client_platform="embedded",
            )
            embed_session = EmbedRuntimeSession.objects.create(
                resource_id=resource_id,
                configuration_id=decision["configuration_id"],
                viewer=user,
                module15_session_id=reader_session.pk,
                session_type="reader",
                origin_domain=normalized_origin,
                expires_at=reader_session.expires_at,
            )
            EmbedSecurityEvent.objects.create(
                resource_id=resource_id,
                configuration_id=decision["configuration_id"],
                event_type="embed.session_started",
                origin_domain=normalized_origin,
                session_reference=embed_session.pk,
            )
            emit_share_event(
                key=f"embed.session_started:{embed_session.pk}",
                resource_id=resource_id,
                event_type="embed.session_started",
                payload={
                    "embed_session_id": str(embed_session.pk),
                    "module15_session_id": str(reader_session.pk),
                    "mode": "paid_authenticated",
                },
            )
        return embed_session, reader_session, progress, page_count, delivery

    def refresh(self, *, user, session_id, origin=""):
        embed_session = EmbedRuntimeSession.objects.filter(
            pk=session_id, viewer=user, status="active"
        ).first()
        if embed_session is None:
            raise DomainError("Embed session was not found.", code="NOT_FOUND", status_code=404)
        now = timezone.now()
        if embed_session.expires_at <= now:
            self.close(user=user, session_id=session_id, status="closed")
            raise DomainError("Embed session expired.", code="EMBED_SESSION_EXPIRED", status_code=410)
        normalized_origin = normalize_origin(origin)
        if normalized_origin != embed_session.origin_domain:
            self._deny(embed_session, "DOMAIN_NOT_ALLOWED")
            raise DomainError("Embed origin is not authorized.", code="DOMAIN_NOT_ALLOWED", status_code=403)
        decision = self.policy.evaluate(
            resource_id=embed_session.resource_id, user=user, origin=origin
        )
        if not decision["allowed"] or decision.get("session_type") != "reader":
            self.close(user=user, session_id=session_id, status="revoked")
            raise DomainError(
                "Embed access is no longer authorized.",
                code=decision["reason_code"] or "EMBED_DISABLED",
                status_code=403,
            )
        if decision["embed_mode"] != "paid_authenticated":
            self.close(user=user, session_id=session_id, status="revoked")
            raise DomainError("Embed mode changed.", code="EMBED_MODE_CHANGED", status_code=403)
        reader_session, progress, delivery = self.reader.get_for_user(
            user=user,
            session_id=embed_session.module15_session_id,
            refresh_delivery=True,
        )
        embed_session.last_activity_at = now
        embed_session.expires_at = reader_session.expires_at
        embed_session.save(update_fields=("last_activity_at", "expires_at"))
        return embed_session, reader_session, progress, delivery

    def close(self, *, user, session_id, status="closed"):
        embed_session = EmbedRuntimeSession.objects.filter(
            pk=session_id, viewer=user, status="active"
        ).first()
        if embed_session is None:
            raise DomainError("Embed session was not found.", code="NOT_FOUND", status_code=404)
        self.reader.close(user=user, session_id=embed_session.module15_session_id)
        embed_session.status = status
        embed_session.closed_at = timezone.now()
        embed_session.save(update_fields=("status", "closed_at", "last_activity_at"))
        return embed_session

    @staticmethod
    def _deny(session, reason):
        EmbedSecurityEvent.objects.create(
            resource_id=session.resource_id,
            configuration_id=session.configuration_id,
            event_type="embed.session_denied",
            reason_code=reason,
            origin_domain=session.origin_domain,
            session_reference=session.pk,
        )
