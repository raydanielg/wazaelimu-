from django.db import transaction
from django.utils import timezone

from apps.payments.models import WebhookEvent
from apps.payments.services.payment_status_service import PaymentStatusService


class WebhookProcessingService:
    @transaction.atomic
    def process(self, event_id):
        event = WebhookEvent.objects.select_for_update().filter(pk=event_id).first()
        if not event:
            return None
        if event.processing_status in {"processed", "duplicate", "rejected", "dead_letter"}:
            return event
        if not (
            event.signature_verified
            and event.merchant_verified
            and event.timestamp_verified
            and event.replay_check_status == "passed"
        ):
            event.processing_status = "rejected"
            event.failure_code = "verification_incomplete"
            event.processed_at = timezone.now()
            event.save(
                update_fields=(
                    "processing_status",
                    "failure_code",
                    "processed_at",
                    "updated_at",
                )
            )
            return event
        event.processing_status = "processing"
        event.save(update_fields=("processing_status", "updated_at"))
        try:
            PaymentStatusService().apply_provider_event(
                webhook_event=event,
                normalized_event=event.safe_payload,
            )
        except Exception:
            event.processing_status = "failed"
            event.retry_count += 1
            event.failure_code = "canonical_event_processing_failed"
            event.save(
                update_fields=(
                    "processing_status",
                    "retry_count",
                    "failure_code",
                    "updated_at",
                )
            )
            raise
        event.processing_status = "processed"
        event.processed_at = timezone.now()
        event.failure_code = ""
        event.save(
            update_fields=(
                "processing_status",
                "processed_at",
                "failure_code",
                "updated_at",
            )
        )
        return event
