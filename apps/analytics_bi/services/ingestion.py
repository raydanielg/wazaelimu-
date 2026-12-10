import hashlib
import json
import uuid
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.analytics_bi.models import (
    AnalyticsDataQualityException,
    AnalyticsEvent,
    AnalyticsSourceReceipt,
)
from apps.commerce.models import OrderItem, PaymentStatusEvent
from apps.reader_player.models import ConsumptionOutboxEvent, LearningProgress
from apps.resources.models import Resource


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


class AnalyticsDataQualityService:
    def record(self, *, exception_type, safe_summary, source_module="", source_event_id=None):
        fingerprint = digest(
            {
                "type": exception_type,
                "source": source_module,
                "event": str(source_event_id or ""),
            }
        )
        item, created = AnalyticsDataQualityException.objects.get_or_create(
            fingerprint=fingerprint,
            defaults={
                "source_module": source_module[:48],
                "source_event_id": source_event_id,
                "exception_type": exception_type[:64],
                "safe_summary": safe_summary[:240],
            },
        )
        if not created:
            AnalyticsDataQualityException.objects.filter(pk=item.pk).update(
                occurrence_count=item.occurrence_count + 1,
                last_seen_at=timezone.now(),
            )
        return item


class AnalyticsEventIngestionService:
    """Consumes only authenticated, durable module-owned sources."""

    def __init__(self, *, quality=None):
        self.quality = quality or AnalyticsDataQualityService()

    @transaction.atomic
    def _begin_source(self, module, source_event_id, payload_digest):
        receipt, created = AnalyticsSourceReceipt.objects.select_for_update().get_or_create(
            source_module=module,
            source_event_id=source_event_id,
            defaults={"payload_digest": payload_digest},
        )
        if not created and receipt.payload_digest != payload_digest:
            receipt.status = "conflict"
            receipt.failure_code = "SOURCE_PAYLOAD_CONFLICT"
            receipt.save(update_fields=("status", "failure_code"))
            self.quality.record(
                exception_type="source_payload_conflict",
                safe_summary="A source event was replayed with changed content.",
                source_module=module,
                source_event_id=source_event_id,
            )
            return receipt, False
        if not created and receipt.status == "processed":
            return receipt, False
        receipt.status = "processing"
        receipt.failure_code = ""
        receipt.save(update_fields=("status", "failure_code"))
        return receipt, True

    def _dimensions(self, resource_id):
        resource = Resource.objects.filter(pk=resource_id).first()
        if not resource:
            return None
        creator = resource.primary_creator_profile_id
        if not creator and resource.owner_type == "creator":
            creator = resource.owner_id
        return {
            "resource_id": resource.pk,
            "creator_reference": creator,
            "category_id": resource.primary_category_id,
            "resource_type_code": resource.resource_type.code,
        }

    def _record_resource_fact(
        self,
        *,
        module,
        source_event_id,
        line_reference,
        event_type,
        resource_id,
        occurred_at,
        payload_digest,
    ):
        dims = self._dimensions(resource_id)
        if dims is None:
            self.quality.record(
                exception_type="missing_resource",
                safe_summary="A trusted source event referenced a missing resource.",
                source_module=module,
                source_event_id=source_event_id,
            )
            return
        local_day = occurred_at.astimezone(ZoneInfo(settings.TIME_ZONE)).date()
        event, created = AnalyticsEvent.objects.get_or_create(
            source_module=module,
            source_event_id=source_event_id,
            source_line_reference=line_reference[:120],
            defaults={
                **dims,
                "event_type": event_type,
                "payload_digest": payload_digest,
                "occurred_at": occurred_at,
                "reporting_date": local_day,
                "qualification_status": "qualified",
                "qualification_reason": "trusted_module_source",
            },
        )
        if not created and event.payload_digest != payload_digest:
            self.quality.record(
                exception_type="analytics_fact_conflict",
                safe_summary="An analytics fact source key has conflicting content.",
                source_module=module,
                source_event_id=source_event_id,
            )

    def consume_payment_capture(self, event):
        if (
            event.event_type != "payment.captured"
            or event.outcome != "processed"
            or not event.order_id
        ):
            return False
        items = list(
            OrderItem.objects.filter(order_id=event.order_id).values(
                "line_reference", "resource_reference"
            )
        )
        if not items:
            self.quality.record(
                exception_type="capture_without_order_items",
                safe_summary="A processed capture has no immutable order items.",
                source_module="commerce",
                source_event_id=event.source_event_id,
            )
            return False
        body = {
            "event_type": event.event_type,
            "outcome": event.outcome,
            "order": event.order.order_reference,
            "amount": str(event.amount),
            "currency": event.currency,
            "occurred_at": event.occurred_at.isoformat(),
            "lines": items,
        }
        source_digest = digest(body)
        with transaction.atomic():
            receipt, should_process = self._begin_source(
                "commerce", event.source_event_id, source_digest
            )
            if not should_process:
                return receipt.status == "processed"
            for item in items:
                self._record_resource_fact(
                    module="commerce",
                    source_event_id=event.source_event_id,
                    line_reference=item["line_reference"],
                    event_type="purchase.captured",
                    resource_id=item["resource_reference"],
                    occurred_at=event.occurred_at,
                    payload_digest=digest(
                        {
                            "source": source_digest,
                            "line": item["line_reference"],
                            "resource": str(item["resource_reference"]),
                        }
                    ),
                )
            receipt.status = "processed"
            receipt.processed_at = timezone.now()
            receipt.save(update_fields=("status", "processed_at"))
        return True

    def consume_reader_event(self, event):
        aliases = {
            "reader.session_started": "reader.session_started",
            "ebook.progress_updated": "ebook.progress_updated",
        }
        canonical = aliases.get(event.event_type)
        payload = event.payload or {}
        if not canonical:
            return False
        try:
            resource_id = uuid.UUID(str(payload["resource_id"]))
        except (KeyError, ValueError, TypeError):
            self.quality.record(
                exception_type="invalid_reader_event",
                safe_summary="A Module 15 event did not contain a valid resource reference.",
                source_module="reader_player",
                source_event_id=event.event_id,
            )
            return False
        source_digest = digest(
            {
                "event_type": event.event_type,
                "resource_id": str(resource_id),
                "occurred_at": event.created_at.isoformat(),
            }
        )
        with transaction.atomic():
            receipt, should_process = self._begin_source(
                "reader_player", event.event_id, source_digest
            )
            if not should_process:
                return receipt.status == "processed"
            self._record_resource_fact(
                module="reader_player",
                source_event_id=event.event_id,
                line_reference="",
                event_type=canonical,
                resource_id=resource_id,
                occurred_at=event.created_at,
                payload_digest=source_digest,
            )
            receipt.status = "processed"
            receipt.processed_at = timezone.now()
            receipt.save(update_fields=("status", "processed_at"))
        return True

    def consume_completion(self, progress):
        if not progress.completed_at:
            return False
        source_id = uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"analytics:module15:completion:{progress.pk}:{progress.completed_at.isoformat()}",
        )
        source_digest = digest(
            {
                "resource_id": str(progress.resource_id),
                "completed_at": progress.completed_at.isoformat(),
                "progress_version": progress.progress_version,
            }
        )
        with transaction.atomic():
            receipt, should_process = self._begin_source(
                "reader_player_progress", source_id, source_digest
            )
            if not should_process:
                return receipt.status == "processed"
            self._record_resource_fact(
                module="reader_player_progress",
                source_event_id=source_id,
                line_reference=str(progress.pk),
                event_type="learning.completed",
                resource_id=progress.resource_id,
                occurred_at=progress.completed_at,
                payload_digest=source_digest,
            )
            receipt.status = "processed"
            receipt.processed_at = timezone.now()
            receipt.save(update_fields=("status", "processed_at"))
        return True

    def poll_sources(self, *, limit=500):
        limit = max(1, min(int(limit), 2000))
        processed_commerce = AnalyticsSourceReceipt.objects.filter(
            source_module="commerce", status__in=("processed", "conflict")
        ).values_list("source_event_id", flat=True)
        processed_reader = AnalyticsSourceReceipt.objects.filter(
            source_module="reader_player", status__in=("processed", "conflict")
        ).values_list("source_event_id", flat=True)
        processed_completion = AnalyticsSourceReceipt.objects.filter(
            source_module="reader_player_progress", status__in=("processed", "conflict")
        ).values_list("source_event_id", flat=True)
        payment_events = (
            PaymentStatusEvent.objects.filter(
                event_type="payment.captured", outcome="processed", order__isnull=False
            )
            .exclude(source_event_id__in=processed_commerce)
            .select_related("order")
            .order_by("occurred_at")[:limit]
        )
        reader_events = (
            ConsumptionOutboxEvent.objects.filter(
                event_type__in=("reader.session_started", "ebook.progress_updated")
            )
            .exclude(event_id__in=processed_reader)
            .order_by("created_at")[:limit]
        )
        completions = LearningProgress.objects.filter(completed_at__isnull=False).order_by(
            "-completed_at"
        )[:limit]
        processed_completion_set = set(processed_completion)
        completions = [
            row
            for row in completions
            if uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"analytics:module15:completion:{row.pk}:{row.completed_at.isoformat()}",
            )
            not in processed_completion_set
        ]
        counts = {"captures": 0, "reader_events": 0, "completions": 0}
        for item in payment_events:
            counts["captures"] += int(self.consume_payment_capture(item))
        for item in reader_events:
            counts["reader_events"] += int(self.consume_reader_event(item))
        for item in completions:
            counts["completions"] += int(self.consume_completion(item))
        return counts
