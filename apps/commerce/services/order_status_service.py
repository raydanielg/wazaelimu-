import uuid
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.commerce.models import (
    CommerceOutboxEvent,
    Order,
    OrderPaymentReference,
    OrderStatusHistory,
    PaymentStatusEvent,
)
from apps.common.exceptions import DomainConflictError, DomainError
from apps.core.middleware.request_context_middleware import get_correlation_id


class OrderStatusService:
    """Projects only canonical, Payments-authenticated event messages."""

    @transaction.atomic
    def record_payment_attempt(self, *, order_reference, payment_attempt_reference):
        order = Order.objects.select_for_update().filter(order_reference=order_reference).first()
        if not order:
            raise DomainError("Order was not found.", code="NOT_FOUND", status_code=404)
        if order.status != "pending_payment":
            raise DomainConflictError("Payment attempts are accepted only for pending orders.")
        previous_attempts = list(order.payment_references.order_by("attempt_sequence"))
        if previous_attempts and previous_attempts[-1].reference_status not in {
            "failed",
            "expired",
        }:
            raise DomainConflictError(
                "A new payment attempt requires the previous attempt to be definitively closed."
            )
        next_sequence = (
            order.payment_references.order_by("-attempt_sequence")
            .values_list("attempt_sequence", flat=True)
            .first()
            or 0
        ) + 1
        attempt, created = OrderPaymentReference.objects.get_or_create(
            payment_attempt_reference=payment_attempt_reference,
            defaults={
                "order": order,
                "attempt_sequence": next_sequence,
                "reference_status": "initiated",
                "initiated_at": timezone.now(),
            },
        )
        if not created and attempt.order_id != order.pk:
            raise DomainConflictError("Payment reference is already linked to another order.")
        return attempt

    @transaction.atomic
    def prepare_payment_retry(self, *, order_reference):
        order = Order.objects.select_for_update().filter(order_reference=order_reference).first()
        if not order:
            raise DomainError("Order was not found.", code="NOT_FOUND", status_code=404)
        latest = order.payment_references.order_by("-attempt_sequence").first()
        if not latest or latest.reference_status not in {"failed", "expired"}:
            raise DomainConflictError(
                "Payment retry requires a definitive failed or expired attempt."
            )
        if order.status not in {"failed", "pending_payment"}:
            raise DomainConflictError("Order is not eligible for a payment retry.")
        now = timezone.now()
        if order.status == "failed":
            order.status = "pending_payment"
            order.failed_at = None
            order.pending_payment_at = now
            order.save(
                update_fields=("status", "failed_at", "pending_payment_at", "updated_at")
            )
            OrderStatusHistory.objects.create(
                order=order,
                previous_status="failed",
                new_status="pending_payment",
                transition_reason="payment_retry_authorized",
                actor_type="system",
                actor_reference=latest.payment_attempt_reference,
                occurred_at=now,
            )
        retry_sequence = latest.attempt_sequence + 1
        self._outbox(
            order=order,
            event_type="commerce.payment.initiation_requested",
            idempotency_key=f"payment-init:{order.order_reference}:{retry_sequence}",
            payload={
                "order_reference": order.order_reference,
                "customer_reference": str(order.customer_id),
                "amount": str(order.total_amount),
                "currency": order.currency,
                "attempt_sequence": retry_sequence,
            },
            correlation_id=get_correlation_id() or "",
        )
        return order

    @transaction.atomic
    def process_verified_payment_event(self, event):
        """Call only from Payments' authenticated canonical-event consumer."""
        required = ("event_id", "event_type", "order_reference", "payment_attempt_reference")
        if any(not event.get(key) for key in required):
            raise DomainError("Payment event is incomplete.", code="INVALID_PAYMENT_EVENT")
        try:
            event_id = uuid.UUID(str(event["event_id"]))
            amount = Decimal(str(event["amount"])) if event.get("amount") is not None else None
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DomainError("Payment event amount is invalid.", code="INVALID_PAYMENT_EVENT") from exc
        if amount is not None and (not amount.is_finite() or amount < 0):
            raise DomainError("Payment event amount is invalid.", code="INVALID_PAYMENT_EVENT")

        duplicate = PaymentStatusEvent.objects.filter(source_event_id=event_id).first()
        if duplicate:
            return duplicate
        order = (
            Order.objects.select_for_update()
            .filter(order_reference=event["order_reference"])
            .first()
        )
        attempt = OrderPaymentReference.objects.filter(
            order=order,
            payment_attempt_reference=event["payment_attempt_reference"],
        ).first() if order else None
        occurred_at = event.get("occurred_at") or timezone.now()
        if isinstance(occurred_at, str):
            occurred_at = parse_datetime(occurred_at)
        if occurred_at is None:
            raise DomainError("Payment event timestamp is invalid.", code="INVALID_PAYMENT_EVENT")
        if not order or not attempt:
            evidence, _ = self._record_event(
                source_event_id=event_id,
                order=order,
                payment_attempt_reference=event["payment_attempt_reference"],
                event_type=event["event_type"],
                amount=amount,
                currency=(event.get("currency") or "").upper(),
                outcome="unmatched_reference",
                occurred_at=occurred_at,
            )
            return evidence

        event_currency = (event.get("currency") or "").upper()
        previous_event = (
            PaymentStatusEvent.objects.filter(
                order=order,
                payment_attempt_reference=attempt.payment_attempt_reference,
                outcome="processed",
            )
            .order_by("-occurred_at")
            .first()
        )
        outcome = "processed"
        if (
            occurred_at < attempt.initiated_at
            or (previous_event and occurred_at < previous_event.occurred_at)
        ):
            outcome = "stale_state"
        elif event_currency != order.currency:
            outcome = "currency_mismatch"
        elif event["event_type"] == "payment.captured" and amount != order.total_amount:
            outcome = "amount_mismatch"
        elif (
            event["event_type"] in {"payment.captured", "payment.failed"}
            and order.status != "pending_payment"
        ) or (
            event["event_type"] == "payment.disputed"
            and order.status not in {"paid", "partially_refunded", "disputed"}
        ) or (
            event["event_type"] in {"payment.pending", "payment.expired"}
            and order.status != "pending_payment"
        ) or (
            event["event_type"] == "payment.refund_requested"
            and order.status not in {"paid", "partially_refunded"}
        ):
            outcome = "stale_state"
        elif event["event_type"] == "payment.refund_completed":
            if order.status not in {"paid", "partially_refunded"} or amount is None:
                outcome = "stale_state"
            elif amount <= 0 or order.completed_refund_amount + amount > order.total_amount:
                outcome = "refund_amount_mismatch"
        elif event["event_type"] not in {
            "payment.failed",
            "payment.captured",
            "payment.disputed",
            "payment.refund_completed",
            "payment.pending",
            "payment.expired",
            "payment.refund_requested",
        }:
            outcome = "unsupported_event"

        evidence, created = self._record_event(
            source_event_id=event_id,
            order=order,
            payment_attempt_reference=attempt.payment_attempt_reference,
            event_type=event["event_type"],
            amount=amount,
            currency=event_currency,
            outcome=outcome,
            occurred_at=occurred_at,
        )
        if not created:
            return evidence
        if outcome != "processed":
            if outcome in {"currency_mismatch", "amount_mismatch", "refund_amount_mismatch"}:
                order.reconciliation_required = True
                order.save(update_fields=("reconciliation_required", "updated_at"))
            return evidence

        now = timezone.now()
        old_status = order.status
        event_type = event["event_type"]
        if event_type == "payment.captured":
            order.status = "paid"
            order.paid_at = occurred_at
            attempt.reference_status = "captured"
            OrderStatusHistory.objects.create(
                order=order,
                previous_status=old_status,
                new_status="paid",
                transition_reason="payment_captured",
                actor_type="payments",
                actor_reference=attempt.payment_attempt_reference,
                source_event_id=event_id,
                correlation_id=event.get("correlation_id") or get_correlation_id() or "",
                occurred_at=occurred_at,
            )
            self._outbox(
                order=order,
                event_type="commerce.order.paid",
                idempotency_key=f"order-paid:{event_id}",
                payload={
                    "order_reference": order.order_reference,
                    "customer_reference": str(order.customer_id),
                    "payment_attempt_reference": attempt.payment_attempt_reference,
                    "amount": str(amount),
                    "currency": event_currency,
                    "paid_at": occurred_at.isoformat(),
                    "items": [
                        {
                            "line_reference": item.line_reference,
                            "resource_reference": str(item.resource_reference),
                            "resource_version_reference": str(item.resource_version_reference or ""),
                            "gross_amount": str(item.original_unit_price * item.quantity),
                            "discount_amount": str(item.discount_amount * item.quantity),
                            "creator_reference": str(item.creator_reference or ""),
                            "owner_type": item.owner_type_snapshot,
                            "owner_reference": str(item.owner_reference),
                            "commission_policy_reference": item.commission_policy_reference,
                            "commission_policy_snapshot": item.commission_policy_snapshot,
                        }
                        for item in order.items.all()
                    ],
                },
                correlation_id=event.get("correlation_id") or "",
            )
        elif event_type == "payment.failed":
            order.status = "failed"
            order.failed_at = occurred_at
            attempt.reference_status = "failed"
            OrderStatusHistory.objects.create(
                order=order,
                previous_status=old_status,
                new_status="failed",
                transition_reason="payment_failed",
                actor_type="payments",
                actor_reference=attempt.payment_attempt_reference,
                source_event_id=event_id,
                correlation_id=event.get("correlation_id") or "",
                occurred_at=occurred_at,
            )
            self._outbox(
                order=order,
                event_type="commerce.order.failed",
                idempotency_key=f"order-failed:{event_id}",
                payload={"order_reference": order.order_reference},
                correlation_id=event.get("correlation_id") or "",
            )
        elif event_type == "payment.disputed":
            order.status = "disputed"
            order.disputed_at = occurred_at
            OrderStatusHistory.objects.create(
                order=order,
                previous_status=old_status,
                new_status="disputed",
                transition_reason="payment_disputed",
                actor_type="payments",
                actor_reference=attempt.payment_attempt_reference,
                source_event_id=event_id,
                correlation_id=event.get("correlation_id") or "",
                occurred_at=occurred_at,
            )
            self._outbox(
                order=order,
                event_type="commerce.order.disputed",
                idempotency_key=f"order-disputed:{event_id}",
                payload={"order_reference": order.order_reference},
                correlation_id=event.get("correlation_id") or "",
            )
        elif event_type == "payment.refund_completed":
            new_refunded = order.completed_refund_amount + amount
            order.completed_refund_amount = new_refunded
            order.status = "refunded" if new_refunded == order.total_amount else "partially_refunded"
            order.refunded_at = occurred_at if order.status == "refunded" else None
            order.partially_refunded_at = (
                occurred_at if order.status == "partially_refunded" else None
            )
            OrderStatusHistory.objects.create(
                order=order,
                previous_status=old_status,
                new_status=order.status,
                transition_reason="refund_completed",
                actor_type="payments",
                actor_reference=attempt.payment_attempt_reference,
                source_event_id=event_id,
                correlation_id=event.get("correlation_id") or "",
                occurred_at=occurred_at,
                metadata={"completed_refund_amount": str(new_refunded)},
            )
            self._outbox(
                order=order,
                event_type=f"commerce.order.{order.status}",
                idempotency_key=f"order-refund:{event_id}",
                payload={
                    "order_reference": order.order_reference,
                    "completed_refund_amount": str(new_refunded),
                    "currency": order.currency,
                },
                correlation_id=event.get("correlation_id") or "",
            )
        attempt.last_status_sync_at = now
        if event_type in {"payment.pending", "payment.expired", "payment.refund_requested"}:
            attempt.reference_status = event_type.removeprefix("payment.")
        attempt.save(update_fields=("reference_status", "last_status_sync_at", "updated_at"))
        order.save()
        return evidence

    @staticmethod
    def _record_event(**fields):
        try:
            with transaction.atomic():
                return PaymentStatusEvent.objects.create(**fields), True
        except IntegrityError:
            return PaymentStatusEvent.objects.get(source_event_id=fields["source_event_id"]), False

    @staticmethod
    def _outbox(*, order, event_type, idempotency_key, payload, correlation_id):
        return CommerceOutboxEvent.objects.get_or_create(
            idempotency_key=idempotency_key,
            defaults={
                "event_type": event_type,
                "correlation_id": correlation_id,
                "order": order,
                "payload": payload,
                "occurred_at": timezone.now(),
            },
        )[0]
