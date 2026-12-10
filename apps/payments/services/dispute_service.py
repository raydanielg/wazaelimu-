from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.payments.models import PaymentDispute
from apps.payments.services.payment_status_service import PaymentStatusService
from apps.payments.services.security import safe_json


class DisputeService:
    @transaction.atomic
    def process_provider_event(self, *, payment_attempt, webhook_event, normalized_event):
        provider_reference = str(normalized_event.get("provider_dispute_reference") or "")
        dispute_reference = str(normalized_event.get("dispute_reference") or "")
        if not provider_reference or not dispute_reference:
            raise DomainError(
                "Provider dispute reference is missing.",
                code="PAYMENT_CALLBACK_INVALID",
            )
        try:
            amount = Decimal(str(normalized_event.get("disputed_amount")))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DomainError("Dispute amount is invalid.", code="PAYMENT_CALLBACK_INVALID") from exc
        if not amount.is_finite() or amount <= 0 or amount > payment_attempt.amount:
            payment_attempt.reconciliation_required = True
            payment_attempt.save(update_fields=("reconciliation_required", "updated_at"))
            raise DomainError("Dispute amount requires reconciliation.", code="PAYMENT_RECONCILIATION_REQUIRED")
        if str(normalized_event.get("currency") or "").upper() != payment_attempt.currency:
            payment_attempt.reconciliation_required = True
            payment_attempt.save(update_fields=("reconciliation_required", "updated_at"))
            raise DomainError("Dispute currency requires reconciliation.", code="PAYMENT_CURRENCY_MISMATCH")

        dispute, created = PaymentDispute.objects.get_or_create(
            payment_attempt=payment_attempt,
            provider_dispute_reference=provider_reference[:180],
            defaults={
                "dispute_reference": dispute_reference[:36],
                "dispute_type": str(normalized_event.get("dispute_type") or "provider_dispute")[:60],
                "dispute_status": str(normalized_event.get("dispute_status") or "open")[:32],
                "disputed_amount": amount,
                "currency": payment_attempt.currency,
                "reason_code": str(normalized_event.get("reason_code") or "")[:100],
                "evidence_deadline": normalized_event.get("evidence_deadline"),
                "received_at": webhook_event.provider_event_timestamp or timezone.now(),
                "safe_metadata": safe_json(normalized_event.get("metadata") or {}),
            },
        )
        if not created:
            dispute.dispute_status = str(
                normalized_event.get("dispute_status") or dispute.dispute_status
            )[:32]
            dispute.outcome = str(normalized_event.get("outcome") or dispute.outcome)[:80]
            dispute.resolved_at = (
                webhook_event.provider_event_timestamp or timezone.now()
                if normalized_event.get("event_type") == "dispute.resolved"
                else dispute.resolved_at
            )
            dispute.safe_metadata = safe_json(normalized_event.get("metadata") or {})
            dispute.save(
                update_fields=(
                    "dispute_status",
                    "outcome",
                    "resolved_at",
                    "safe_metadata",
                    "updated_at",
                )
            )

        event_type = normalized_event.get("event_type")
        if event_type == "dispute.opened":
            updated = PaymentStatusService().transition(
                attempt_reference=payment_attempt.public_reference,
                new_status="disputed",
                source="provider_webhook",
                source_event_reference=str(webhook_event.pk),
                reason_code="provider_dispute_opened",
                occurred_at=webhook_event.provider_event_timestamp or timezone.now(),
            )
            if updated and updated.status == "disputed":
                PaymentStatusService().publish_canonical_event(
                    attempt=updated,
                    event_type="payment.disputed",
                    source_reference=provider_reference,
                    provider_reference=payment_attempt.provider_transaction_reference,
                    occurred_at=webhook_event.provider_event_timestamp or timezone.now(),
                    verified_source="provider_webhook",
                    extra={"dispute_reference": dispute.dispute_reference},
                )
        return dispute
