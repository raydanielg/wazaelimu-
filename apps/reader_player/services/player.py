from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.reader_player.integrations.audit import ConsumptionAudit
from apps.reader_player.integrations.entitlements import EntitlementAuthorization
from apps.reader_player.integrations.media_delivery import VideoPlaybackIntegration
from apps.reader_player.integrations.resources import ResourceConsumptionIntegration
from apps.reader_player.models import PlayerSession
from apps.reader_player.services.events import emit_consumption_event


class PlayerSessionService:
    def __init__(self, *, authorization=None, resources=None, delivery=None, audit=None):
        self.authorization = authorization or EntitlementAuthorization()
        self.resources = resources or ResourceConsumptionIntegration()
        self.delivery = delivery or VideoPlaybackIntegration()
        self.audit = audit or ConsumptionAudit()

    def configuration(self, *, user, resource_id, resource_version_id):
        decision = self.authorization.check(
            user=user,
            resource_id=resource_id,
            resource_version_id=resource_version_id,
            access_type="stream",
        )
        if not decision["allowed"]:
            raise DomainError(
                "Resource access is not authorized.",
                code=decision["reason_code"],
                status_code=403,
            )
        asset, error = self.resources.video_asset(
            resource_id=resource_id, version_id=resource_version_id
        )
        if error:
            raise DomainError(
                "Video resource is not available.",
                code=error,
                status_code=409,
            )
        capability = self.delivery.capability(asset)
        return {
            "resource_id": str(resource_id),
            "resource_version_id": str(resource_version_id),
            "playback_available": capability["available"],
            "reason_code": capability["reason_code"],
            "captions": [],
            "quality_profiles": [],
        }

    def start(
        self,
        *,
        user,
        resource_id,
        resource_version_id,
        client_platform="web",
        device_reference="",
        correlation_id="",
    ):
        decision = self.authorization.check(
            user=user,
            resource_id=resource_id,
            resource_version_id=resource_version_id,
            access_type="stream",
        )
        if not decision["allowed"]:
            raise DomainError(
                "Resource access is not authorized.",
                code=decision["reason_code"],
                status_code=403,
            )
        asset, error = self.resources.video_asset(
            resource_id=resource_id, version_id=resource_version_id
        )
        if error:
            raise DomainError(
                "Video resource is not available.",
                code=error,
                status_code=409,
            )
        now = timezone.now()
        with transaction.atomic():
            session = PlayerSession.objects.create(
                user=user,
                resource_id=resource_id,
                resource_version_id=resource_version_id,
                entitlement_id=decision["entitlement_id"],
                media_asset_id=asset.pk,
                device_reference_hash=self._device_hash(device_reference),
                client_platform=client_platform,
                session_status="failed",
                started_at=now,
                expires_at=now,
                ended_at=now,
                termination_reason="provider_unavailable",
                failure_code="VIDEO_PLAYBACK_PROVIDER_UNAVAILABLE",
                last_access_check_at=now,
                correlation_id=correlation_id,
            )
            emit_consumption_event(
                key=f"player.session_unavailable:{session.pk}",
                event_type="player.session_unavailable",
                aggregate_reference=session.pk,
                correlation_id=correlation_id,
                payload={
                    "session_id": str(session.pk),
                    "resource_id": str(resource_id),
                    "resource_version_id": str(resource_version_id),
                    "failure_code": session.failure_code,
                },
            )
            self.audit.record(
                action="player.session.failed",
                user=user,
                object_type="player_session",
                object_id=session.pk,
                metadata={"reason_code": session.failure_code},
            )
        raise DomainError(
            "Video playback is not configured for this resource.",
            code="VIDEO_PLAYBACK_PROVIDER_UNAVAILABLE",
            status_code=503,
        )

    @staticmethod
    def _device_hash(value):
        import hashlib

        if not value:
            return ""
        return hashlib.sha256(str(value).strip()[:160].encode()).hexdigest()

    def get_for_user(self, *, user, session_id):
        session = PlayerSession.objects.filter(user=user, pk=session_id).first()
        if session is None:
            raise DomainError("Player session was not found.", code="NOT_FOUND", status_code=404)
        if session.expires_at <= timezone.now() and session.session_status in {
            "created",
            "active",
            "paused",
            "interrupted",
        }:
            PlayerSession.objects.filter(pk=session.pk).update(
                session_status="expired", ended_at=timezone.now()
            )
            raise DomainError(
                "Player session has expired.",
                code="PLAYER_SESSION_EXPIRED",
                status_code=410,
            )
        decision = self.authorization.check(
            user=user,
            resource_id=session.resource_id,
            resource_version_id=session.resource_version_id,
            access_type="stream",
        )
        if not decision["allowed"] and session.session_status not in {"failed", "closed"}:
            self.revoke(session, decision["reason_code"])
            raise DomainError(
                "Player access is no longer authorized.",
                code="PLAYER_ACCESS_REVOKED",
                status_code=403,
            )
        return session

    def heartbeat(self, *, user, session_id, position_seconds, sequence_number):
        session = self.get_for_user(user=user, session_id=session_id)
        if session.session_status != "active":
            raise DomainError(
                "Player session is not active.",
                code="PLAYER_SESSION_NOT_ACTIVE",
                status_code=409,
            )
        # No trusted playback provider is configured to attest duration/position.
        raise DomainError(
            "Playback heartbeats are unavailable until a provider is configured.",
            code="VIDEO_PLAYBACK_PROVIDER_UNAVAILABLE",
            status_code=503,
        )

    def close(self, *, user, session_id):
        session = PlayerSession.objects.filter(user=user, pk=session_id).first()
        if session is None:
            raise DomainError("Player session was not found.", code="NOT_FOUND", status_code=404)
        if session.session_status not in {"closed", "completed", "expired", "revoked"}:
            now = timezone.now()
            session.session_status = "closed"
            session.ended_at = now
            session.termination_reason = "user_closed"
            session.save(
                update_fields=(
                    "session_status",
                    "ended_at",
                    "termination_reason",
                    "updated_at",
                )
            )
        return session

    def revoke(self, session, reason):
        session.session_status = "revoked"
        session.ended_at = timezone.now()
        session.termination_reason = reason[:100]
        session.save(
            update_fields=("session_status", "ended_at", "termination_reason", "updated_at")
        )
