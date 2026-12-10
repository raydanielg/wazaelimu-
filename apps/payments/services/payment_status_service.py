import uuid
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.payments.models import (
    ACTIVE_PAYMENT_STATUSES,
    PAYMENT_STATUSES,
    PaymentAttempt,
    PaymentReconciliationException,
    PaymentStatusHistory,
    ProviderTransaction,
)
from apps.payments.services.payment_event_service import PaymentEventService
from apps.payments.services.security import safe_json

_ALLOWED_TRANSITIONS = {
    "created": {"initiating", "pending", "failed", "cancelled"},
    "initiating": {
        "pending",
        "requires_customer_action",
        "authorized",
        "processing",
        "captured",
        "failed",
        "expired",
        "cancelled",
    },
    "pending": {
        "requires_customer_action",
        "authorized",
        "processing",
        "captured",
        "failed",
        "expired",
        "cancelled",
        "disputed",
    },
    "requires_customer_action": {
        "pending",
        "authorized",
        "processing",
        "captured",
        "failed",
        "expired",
        "cancelled",
    },
    "authorized": {"processing", "captured", "failed", "expired", "cancelled", "disputed"},
    "processing": {"captured", "failed", "expired", "reversed", "disputed"},
    "captured": {"reversed", "disputed"},
    "disputed": {"reversed"},
    "failed": set(),
    "expired": set(),
    "cancelled": set(),
    "reversed": set(),
}


class PaymentStatusService:
    @transaction.atomic
    def transition(
        self,
        *,
        attempt_reference,
        new_status,
        source,
        source_event_reference="",
        reason_code="",
        occurred_at=None,
        safe_metadata=None,
    ):
        if new_status not in dict(PAYMENT_STATUSES):
            raise ValueError("Unknown canonical payment status.")
        if new_status in {"captured", "failed", "expired", "cancelled", "reversed", "disputed"}:
            trusted_sources = {
                "provider_webhook",
                "provider_status_inquiry",
                "provider_response",
            }
            if source not in trusted_sources or not source_event_reference:
                raise ValueError("Terminal payment status requires verified provider evidence.")
        attempt = PaymentAttempt.objects.select_for_update().filter(
            public_reference=attempt_reference
        ).first()
        if attempt is None:
            return None
        if new_status == attempt.status:
            return attempt
        if new_status not in _ALLOWED_TRANSITIONS.get(attempt.status, set()):
            return attempt
        occurred_at = occurred_at or timezone.now()
        previous_status = attempt.status
        attempt.status = new_status
        if new_status == "initiating":
            attempt.initiated_at = occurred_at
        elif new_status == "authorized":
            attempt.authorized_at = occurred_at
        elif new_status == "captured":
            attempt.captured_at = occurred_at
        elif new_status == "failed":
            attempt.failed_at = occurred_at
        elif new_status == "expired":
            attempt.expired_at = occurred_at
        attempt.save()
        PaymentStatusHistory.objects.create(
            payment_attempt=attempt,
            previous_status=previous_status,
            new_status=new_status,
            source=source,
            source_event_reference=source_event_reference,
            reason_code=reason_code,
            safe_metadata=safe_json(safe_metadata or {}),
            occurred_at=occurred_at,
            correlation_id=attempt.correlation_id,
        )
        return attempt

    @transaction.atomic
    def apply_provider_event(self, *, webhook_event, normalized_event):
        attempt = PaymentAttempt.objects.select_for_update().filter(
            public_reference=normalized_event.get("payment_reference", "")
        ).select_related("provider_account").first()
        if attempt is None or attempt.provider_account_id != webhook_event.provider_account_id:
            raise ValueError("Verified provider event does not match a payment attempt.")

        occurred_at = normalized_event.get("occurred_at")
        if isinstance(occurred_at, str):
            occurred_at = parse_datetime(occurred_at)
        if occurred_at is None:
            raise ValueError("Provider event timestamp is missing.")

        amount = normalized_event.get("amount")
        currency = str(normalized_event.get("currency", "")).upper()
        merchant_reference = normalized_event.get("merchant_reference", "")
        provider_reference = normalized_event.get("provider_transaction_reference", "")
        event_type = normalized_event.get("event_type")
        if event_type in {"refund.completed", "refund.failed"}:
            from apps.payments.services.refund_service import RefundService

            return RefundService().process_provider_event(
                payment_attempt=attempt,
                webhook_event=webhook_event,
                normalized_event=normalized_event,
            )
        if event_type in {"dispute.opened", "dispute.updated", "dispute.resolved"}:
            from apps.payments.services.dispute_service import DisputeService

            return DisputeService().process_provider_event(
                payment_attempt=attempt,
                webhook_event=webhook_event,
                normalized_event=normalized_event,
            )
        try:
            event_amount = Decimal(str(amount)) if amount is not None else None
        except (InvalidOperation, TypeError, ValueError):
            event_amount = None
        invalid_amount = amount is not None and (
            event_amount is None or not event_amount.is_finite()
        )
        if (
            currency != attempt.currency
            or merchant_reference != attempt.provider_account.merchant_reference
            or invalid_amount
            or (
                event_type == "payment.captured"
                and (event_amount is None or event_amount != attempt.amount)
            )
            or (
                event_type != "payment.captured"
                and event_amount is not None
                and (not event_amount.is_finite() or event_amount > attempt.amount)
            )
        ):
            attempt.reconciliation_required = True
            attempt.save(update_fields=("reconciliation_required", "updated_at"))
            PaymentReconciliationException.objects.create(
                payment_attempt=attempt,
                provider_transaction_reference=provider_reference,
                exception_type=(
                    "currency_mismatch"
                    if currency != attempt.currency
                    else "amount_mismatch"
                    if invalid_amount
                    or (
                        event_type == "payment.captured"
                        and (event_amount is None or event_amount != attempt.amount)
                    )
                    else "merchant_mismatch"
                ),
                amount=event_amount if event_amount and event_amount.is_finite() else None,
                currency=currency,
            )
            return attempt

        target = {
            "payment.initiated": "initiating",
            "payment.pending": "pending",
            "payment.requires_customer_action": "requires_customer_action",
            "payment.authorized": "authorized",
            "payment.processing": "processing",
            "payment.captured": "captured",
            "payment.failed": "failed",
            "payment.expired": "expired",
            "payment.cancelled": "cancelled",
            "payment.reversed": "reversed",
            "payment.disputed": "disputed",
        }.get(event_type)
        if target is None:
            raise ValueError("Unsupported canonical provider event.")
        if target == "captured" and not provider_reference:
            attempt.reconciliation_required = True
            attempt.save(update_fields=("reconciliation_required", "updated_at"))
            PaymentReconciliationException.objects.create(
                payment_attempt=attempt,
                exception_type="provider_reference_missing",
                amount=attempt.amount,
                currency=attempt.currency,
            )
            return attempt
        if (
            target == "captured"
            and attempt.status == "captured"
            and provider_reference != attempt.provider_transaction_reference
        ):
            attempt.reconciliation_required = True
            attempt.save(update_fields=("reconciliation_required", "updated_at"))
            PaymentReconciliationException.objects.create(
                payment_attempt=attempt,
                provider_transaction_reference=provider_reference,
                exception_type="duplicate_provider_transaction",
                amount=attempt.amount,
                currency=attempt.currency,
            )
            return attempt
        existing_transaction = ProviderTransaction.objects.filter(
            provider_account=attempt.provider_account,
            provider_transaction_reference=provider_reference,
        ).first() if provider_reference else None
        if existing_transaction and existing_transaction.payment_attempt_id != attempt.pk:
            attempt.reconciliation_required = True
            attempt.save(update_fields=("reconciliation_required", "updated_at"))
            PaymentReconciliationException.objects.create(
                payment_attempt=attempt,
                provider_transaction_reference=provider_reference,
                exception_type="duplicate_provider_transaction",
                amount=attempt.amount,
                currency=attempt.currency,
            )
            return attempt
        transaction_record = None
        if target in {"captured", "failed", "disputed", "reversed"} and provider_reference:
            transaction_record, created = ProviderTransaction.objects.get_or_create(
                provider_account=attempt.provider_account,
                provider_transaction_reference=provider_reference,
                defaults={
                    "payment_attempt": attempt,
                    "provider_order_reference": str(
                        normalized_event.get("provider_order_reference") or ""
                    )[:180],
                    "merchant_reference": merchant_reference,
                    "provider_status": target,
                    "amount": attempt.amount,
                    "currency": attempt.currency,
                    "last_verified_at": timezone.now(),
                    "safe_metadata": safe_json(normalized_event.get("metadata") or {}),
                },
            )
            if not created and transaction_record.payment_attempt_id != attempt.pk:
                attempt.reconciliation_required = True
                attempt.save(update_fields=("reconciliation_required", "updated_at"))
                PaymentReconciliationException.objects.create(
                    payment_attempt=attempt,
                    provider_transaction_reference=provider_reference,
                    exception_type="duplicate_provider_transaction",
                    amount=attempt.amount,
                    currency=attempt.currency,
                )
                return attempt
        latest = attempt.status_history.order_by("-occurred_at").first()
        if latest and occurred_at < latest.occurred_at:
            attempt.reconciliation_required = True
            attempt.save(update_fields=("reconciliation_required", "updated_at"))
            return attempt
        previous_status = attempt.status
        if previous_status == target:
            return attempt
        updated = self.transition(
            attempt_reference=attempt.public_reference,
            new_status=target,
            source="provider_webhook",
            source_event_reference=str(webhook_event.pk),
            reason_code=str(normalized_event.get("reason_code") or "")[:100],
            occurred_at=occurred_at,
            safe_metadata=normalized_event.get("metadata") or {},
        )
        if updated.status != target:
            updated.reconciliation_required = True
            updated.save(update_fields=("reconciliation_required", "updated_at"))
            PaymentReconciliationException.objects.create(
                payment_attempt=updated,
                provider_transaction_reference=provider_reference,
                exception_type="status_mismatch",
                amount=updated.amount,
                currency=updated.currency,
            )
            return updated
        if target in {"captured", "failed", "disputed", "reversed"} and provider_reference:
            attempt.provider_transaction_reference = provider_reference
            attempt.save(update_fields=("provider_transaction_reference", "updated_at"))
            transaction_record.provider_status = target
            transaction_record.last_verified_at = timezone.now()
            transaction_record.save(
                update_fields=("provider_status", "last_verified_at", "updated_at")
            )

        self.publish_canonical_event(
            attempt=attempt,
            event_type=event_type,
            source_reference=str(webhook_event.provider_event_id or webhook_event.pk),
            provider_reference=provider_reference,
            occurred_at=occurred_at,
            verified_source="provider_webhook",
        )
        return updated

    def publish_canonical_event(
        self,
        *,
        attempt,
        event_type,
        source_reference,
        provider_reference="",
        occurred_at=None,
        verified_source,
        extra=None,
    ):
        occurred_at = occurred_at or timezone.now()
        event_uuid = uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"payment:{attempt.pk}:{event_type}:{source_reference}",
        )
        payload = {
            "event_id": str(event_uuid),
            "event_type": event_type,
            "payment_attempt_reference": attempt.public_reference,
            "provider_transaction_reference": provider_reference,
            "order_reference": attempt.order_reference,
            "customer_reference": str(attempt.customer_reference),
            "amount": str(attempt.amount),
            "currency": attempt.currency,
            "occurred_at": occurred_at.isoformat(),
            "verified_source": verified_source,
            "correlation_id": attempt.correlation_id,
        }
        if extra:
            payload.update(safe_json(extra))
        outbox = PaymentEventService().publish(
            event_type=event_type,
            idempotency_key=f"payment-event:{attempt.pk}:{event_type}:{source_reference}",
            aggregate_reference=attempt.public_reference,
            payload=payload,
            correlation_id=attempt.correlation_id,
        )
        if event_type in {
            "payment.pending",
            "payment.expired",
            "payment.captured",
            "payment.failed",
            "payment.disputed",
            "payment.refund_requested",
            "payment.refund_completed",
        }:
            from apps.payments.tasks import dispatch_commerce_payment_event_task

            transaction.on_commit(
                lambda: dispatch_commerce_payment_event_task.delay(str(outbox.pk))
            )
        return outbox

    @staticmethod
    def has_active_attempt(order_reference):
        return PaymentAttempt.objects.filter(
            order_reference=order_reference, status__in=ACTIVE_PAYMENT_STATUSES
        ).exists()
