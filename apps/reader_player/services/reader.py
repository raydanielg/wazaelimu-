import hashlib
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.reader_player.integrations.audit import ConsumptionAudit
from apps.reader_player.integrations.entitlements import EntitlementAuthorization
from apps.reader_player.integrations.media_delivery import DocumentDeliveryIntegration
from apps.reader_player.integrations.resources import ResourceConsumptionIntegration
from apps.reader_player.models import (
    LearningProgress,
    ProgressEvent,
    ReaderSession,
)
from apps.reader_player.services.events import emit_consumption_event, progress_digest


class ReaderSessionService:
    def __init__(self, *, authorization=None, resources=None, delivery=None, audit=None):
        self.authorization = authorization or EntitlementAuthorization()
        self.resources = resources or ResourceConsumptionIntegration()
        self.delivery = delivery or DocumentDeliveryIntegration()
        self.audit = audit or ConsumptionAudit()

    def configuration(self, *, user, resource_id, resource_version_id):
        decision = self.authorization.check(
            user=user,
            resource_id=resource_id,
            resource_version_id=resource_version_id,
            access_type="read",
        )
        self._require_access(decision)
        content, error = self.resources.reader_asset(
            resource_id=resource_id, version_id=resource_version_id
        )
        if error:
            raise DomainError(
                "The resource is not available in a supported reader format.",
                code=error,
                status_code=409,
            )
        progress = LearningProgress.objects.filter(
            user=user,
            resource_id=resource_id,
            resource_version_id=resource_version_id,
            content_type="ebook",
        ).first()
        return {
            "format": "pdf",
            "page_count": content["page_count"],
            "supported_progress_unit": "page",
            "initial_position": progress.last_position if progress else Decimal("1"),
            "progress_version": progress.progress_version if progress else 0,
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
        with transaction.atomic():
            decision = self.authorization.check(
                user=user,
                resource_id=resource_id,
                resource_version_id=resource_version_id,
                access_type="read",
            )
            self._require_access(decision)
            content, error = self.resources.reader_asset(
                resource_id=resource_id, version_id=resource_version_id
            )
            if error:
                raise DomainError(
                    "The resource is not available in a supported reader format.",
                    code=error,
                    status_code=409,
                )
            now = timezone.now()
            idle_seconds = max(
                60, int(getattr(settings, "READER_PLAYER_IDLE_SECONDS", 1800))
            )
            max_seconds = max(
                idle_seconds,
                int(getattr(settings, "READER_PLAYER_MAX_SESSION_SECONDS", 28800)),
            )
            session = ReaderSession.objects.create(
                user=user,
                resource_id=resource_id,
                resource_version_id=resource_version_id,
                entitlement_id=decision["entitlement_id"],
                media_asset_id=content["asset"].pk,
                content_format="pdf",
                page_count=content["page_count"],
                device_reference_hash=self._device_hash(device_reference),
                client_platform=client_platform,
                session_status="active",
                opened_at=now,
                last_activity_at=now,
                expires_at=now + timedelta(seconds=idle_seconds),
                max_expires_at=now + timedelta(seconds=max_seconds),
                last_access_check_at=now,
                correlation_id=correlation_id,
            )
            progress, _ = LearningProgress.objects.get_or_create(
                user=user,
                resource_id=resource_id,
                resource_version_id=resource_version_id,
                content_type="ebook",
                defaults={
                    "last_position": Decimal("1"),
                    "position_unit": "page",
                    "last_opened_at": now,
                    "last_activity_at": now,
                    "last_session_type": "reader",
                    "last_session_id": session.pk,
                    "sync_source": client_platform,
                },
            )
            if progress.last_session_id != session.pk:
                progress.last_opened_at = now
                progress.last_session_type = "reader"
                progress.last_session_id = session.pk
                progress.sync_source = client_platform
                progress.save(
                    update_fields=(
                        "last_opened_at",
                        "last_session_type",
                        "last_session_id",
                        "sync_source",
                        "updated_at",
                    )
                )
            delivery = self.delivery.issue_read_delivery(
                user=user,
                asset=content["asset"],
                resource_id=resource_id,
                resource_version_id=resource_version_id,
            )
            emit_consumption_event(
                key=f"reader.session_started:{session.pk}",
                event_type="reader.session_started",
                aggregate_reference=session.pk,
                correlation_id=correlation_id,
                payload={
                    "session_id": str(session.pk),
                    "resource_id": str(resource_id),
                    "resource_version_id": str(resource_version_id),
                    "content_format": "pdf",
                },
            )
            self.audit.record(
                action="reader.session.started",
                user=user,
                object_type="reader_session",
                object_id=session.pk,
                metadata={"resource_id": str(resource_id), "format": "pdf"},
            )
            return session, progress, content["page_count"], delivery

    def get_for_user(self, *, user, session_id, refresh_delivery=False):
        session = ReaderSession.objects.filter(user=user, pk=session_id).first()
        if session is None:
            raise DomainError("Reader session was not found.", code="NOT_FOUND", status_code=404)
        self._ensure_live(session)
        if refresh_delivery and session.session_status != "active":
            raise DomainError(
                "A paused reader session cannot refresh protected content.",
                code="READER_SESSION_NOT_ACTIVE",
                status_code=409,
            )
        decision = self.authorization.check(
            user=user,
            resource_id=session.resource_id,
            resource_version_id=session.resource_version_id,
            access_type="read",
        )
        if not decision["allowed"]:
            self._revoke(session, decision["reason_code"])
            raise DomainError(
                "Reader access is no longer authorized.",
                code="READER_ACCESS_REVOKED",
                status_code=403,
            )
        content, error = self.resources.reader_asset(
            resource_id=session.resource_id, version_id=session.resource_version_id
        )
        if error or content["asset"].pk != session.media_asset_id:
            self._revoke(session, error or "RESOURCE_VERSION_CHANGED")
            raise DomainError(
                "Reader content is no longer available.",
                code="READER_CONTENT_UNAVAILABLE",
                status_code=409,
            )
        now = timezone.now()
        delivery = None
        if refresh_delivery:
            delivery = self.delivery.issue_read_delivery(
                user=user,
                asset=content["asset"],
                resource_id=session.resource_id,
                resource_version_id=session.resource_version_id,
            )
        session.last_activity_at = now
        session.last_access_check_at = now
        session.expires_at = min(
            now + timedelta(seconds=self._idle_seconds()), session.max_expires_at
        )
        session.save(
            update_fields=(
                "last_activity_at",
                "last_access_check_at",
                "expires_at",
                "updated_at",
            )
        )
        progress = LearningProgress.objects.filter(
            user=user,
            resource_id=session.resource_id,
            resource_version_id=session.resource_version_id,
            content_type="ebook",
        ).first()
        return session, progress, delivery

    def record_progress(
        self,
        *,
        user,
        session_id,
        event_id,
        sequence_number,
        page,
        expected_progress_version,
        occurred_at=None,
    ):
        with transaction.atomic():
            session = ReaderSession.objects.select_for_update().filter(
                user=user, pk=session_id
            ).first()
            if session is None:
                raise DomainError("Reader session was not found.", code="NOT_FOUND", status_code=404)
            self._ensure_live(session)
            if session.session_status != "active":
                raise DomainError(
                    "Reader session is not active.",
                    code="READER_SESSION_NOT_ACTIVE",
                    status_code=409,
                )
            decision = self.authorization.check(
                user=user,
                resource_id=session.resource_id,
                resource_version_id=session.resource_version_id,
                access_type="read",
            )
            self._require_access(decision)
            content, error = self.resources.reader_asset(
                resource_id=session.resource_id, version_id=session.resource_version_id
            )
            if error or content["asset"].pk != session.media_asset_id:
                raise DomainError(
                    "Reader content is no longer available.",
                    code="READER_CONTENT_UNAVAILABLE",
                    status_code=409,
                )
            if page < 1 or page > session.page_count:
                raise DomainError(
                    "Page position is outside the document.",
                    code="PROGRESS_POSITION_INVALID",
                    status_code=400,
                )
            now = timezone.now()
            if occurred_at and (
                timezone.is_naive(occurred_at)
                or occurred_at > now + timedelta(minutes=1)
                or occurred_at < session.opened_at - timedelta(minutes=5)
            ):
                raise DomainError(
                    "Progress timestamp is invalid.",
                    code="PROGRESS_TIMESTAMP_INVALID",
                    status_code=400,
                )
            progress, _ = LearningProgress.objects.get_or_create(
                user=user,
                resource_id=session.resource_id,
                resource_version_id=session.resource_version_id,
                content_type="ebook",
                defaults={
                    "last_position": Decimal("1"),
                    "position_unit": "page",
                    "last_session_type": "reader",
                    "last_session_id": session.pk,
                    "sync_source": session.client_platform,
                },
            )
            payload = {
                "page": page,
                "sequence_number": sequence_number,
                "expected_progress_version": expected_progress_version,
                "resource_id": str(session.resource_id),
                "resource_version_id": str(session.resource_version_id),
            }
            digest = progress_digest(payload)
            prior_event = ProgressEvent.objects.filter(
                session_type="reader", session_id=session.pk, event_id=event_id
            ).first()
            if prior_event:
                if prior_event.payload_hash != digest:
                    raise DomainError(
                        "Progress event ID was replayed with a different payload.",
                        code="PROGRESS_EVENT_CONFLICT",
                        status_code=409,
                    )
                return progress
            if sequence_number <= session.last_sequence_number:
                raise DomainError(
                    "Progress sequence is stale.",
                    code="PROGRESS_SEQUENCE_STALE",
                    status_code=409,
                )
            progress = LearningProgress.objects.select_for_update().get(pk=progress.pk)
            if expected_progress_version != progress.progress_version:
                raise DomainError(
                    "Progress changed on another session; refresh before retrying.",
                    code="PROGRESS_VERSION_CONFLICT",
                    status_code=409,
                    details={
                        "progress_version": progress.progress_version,
                        "last_position": str(progress.last_position),
                        "position_unit": progress.position_unit,
                    },
                )
            percentage = (Decimal(page) * Decimal(100) / Decimal(session.page_count)).quantize(
                Decimal("0.01")
            )
            ProgressEvent.objects.create(
                user=user,
                session_type="reader",
                session_id=session.pk,
                event_id=event_id,
                event_type="reader.progress_updated",
                sequence_number=sequence_number,
                payload_hash=digest,
                resource_id=session.resource_id,
                resource_version_id=session.resource_version_id,
                content_type="ebook",
                position_value=Decimal(page),
                position_unit="page",
                completion_percentage=min(percentage, Decimal("100.00")),
                client_occurred_at=occurred_at,
                received_at=now,
            )
            progress.last_position = Decimal(page)
            progress.position_unit = "page"
            progress.completion_percentage = min(percentage, Decimal("100.00"))
            progress.last_activity_at = now
            progress.last_session_type = "reader"
            progress.last_session_id = session.pk
            progress.progress_version += 1
            progress.sync_source = session.client_platform
            progress.save()
            session.last_sequence_number = sequence_number
            session.last_activity_at = now
            session.last_progress_sync_at = now
            session.last_access_check_at = now
            session.expires_at = min(
                now + timedelta(seconds=self._idle_seconds()), session.max_expires_at
            )
            session.save(
                update_fields=(
                    "last_sequence_number",
                    "last_activity_at",
                    "last_progress_sync_at",
                    "last_access_check_at",
                    "expires_at",
                    "updated_at",
                )
            )
            emit_consumption_event(
                key=f"reader.progress:{session.pk}:{event_id}",
                event_type="ebook.progress_updated",
                aggregate_reference=session.pk,
                correlation_id=session.correlation_id,
                payload={
                    "session_id": str(session.pk),
                    "resource_id": str(session.resource_id),
                    "resource_version_id": str(session.resource_version_id),
                    "position": page,
                    "position_unit": "page",
                    "progress_version": progress.progress_version,
                },
            )
            return progress

    def pause(self, *, user, session_id):
        session = ReaderSession.objects.filter(user=user, pk=session_id).first()
        if session is None:
            raise DomainError("Reader session was not found.", code="NOT_FOUND", status_code=404)
        self._ensure_live(session)
        session.session_status = "paused"
        session.last_activity_at = timezone.now()
        session.save(update_fields=("session_status", "last_activity_at", "updated_at"))
        self.audit.record(
            action="reader.session.paused",
            user=user,
            object_type="reader_session",
            object_id=session.pk,
        )
        return session

    def resume(self, *, user, session_id):
        session = ReaderSession.objects.filter(user=user, pk=session_id).first()
        if session is None:
            raise DomainError("Reader session was not found.", code="NOT_FOUND", status_code=404)
        self._ensure_live(session)
        decision = self.authorization.check(
            user=user,
            resource_id=session.resource_id,
            resource_version_id=session.resource_version_id,
            access_type="read",
        )
        self._require_access(decision)
        session.session_status = "active"
        session.last_activity_at = timezone.now()
        session.save(update_fields=("session_status", "last_activity_at", "updated_at"))
        self.audit.record(
            action="reader.session.resumed",
            user=user,
            object_type="reader_session",
            object_id=session.pk,
        )
        return self.get_for_user(user=user, session_id=session.pk, refresh_delivery=True)

    def close(self, *, user, session_id):
        session = ReaderSession.objects.filter(user=user, pk=session_id).first()
        if session is None:
            raise DomainError("Reader session was not found.", code="NOT_FOUND", status_code=404)
        if session.session_status not in {"closed", "expired", "revoked"}:
            now = timezone.now()
            session.session_status = "closed"
            session.closed_at = now
            session.last_activity_at = now
            session.save(
                update_fields=("session_status", "closed_at", "last_activity_at", "updated_at")
            )
            self.audit.record(
                action="reader.session.closed",
                user=user,
                object_type="reader_session",
                object_id=session.pk,
            )
            emit_consumption_event(
                key=f"reader.session_closed:{session.pk}",
                event_type="reader.session_closed",
                aggregate_reference=session.pk,
                correlation_id=session.correlation_id,
                payload={"session_id": str(session.pk)},
            )
        return session

    def _revoke(self, session, reason):
        session.session_status = "revoked"
        session.failure_code = reason[:80]
        session.closed_at = timezone.now()
        session.save(
            update_fields=("session_status", "failure_code", "closed_at", "updated_at")
        )
        self.audit.record(
            action="reader.session.revoked",
            user=session.user,
            object_type="reader_session",
            object_id=session.pk,
            metadata={"reason_code": reason},
        )

    @staticmethod
    def _ensure_live(session):
        if session.session_status not in {"active", "paused"}:
            raise DomainError(
                "Reader session is not available.",
                code="READER_SESSION_UNAVAILABLE",
                status_code=409,
            )
        if session.expires_at <= timezone.now() or session.max_expires_at <= timezone.now():
            ReaderSession.objects.filter(pk=session.pk).update(
                session_status="expired", closed_at=timezone.now()
            )
            raise DomainError(
                "Reader session has expired.",
                code="READER_SESSION_EXPIRED",
                status_code=410,
            )

    @staticmethod
    def _require_access(decision):
        if not decision["allowed"]:
            raise DomainError(
                "Resource access is not authorized.",
                code=decision["reason_code"],
                status_code=403,
            )

    @staticmethod
    def _idle_seconds():
        return max(60, int(getattr(settings, "READER_PLAYER_IDLE_SECONDS", 1800)))

    @staticmethod
    def _device_hash(value):
        if not value:
            return ""
        return hashlib.sha256(str(value).strip()[:160].encode()).hexdigest()
