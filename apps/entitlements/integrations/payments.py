from decimal import Decimal, InvalidOperation
from uuid import UUID

from apps.common.exceptions import DomainError
from apps.payments.models import PaymentAttempt, PaymentEventOutbox, Refund

TRUSTED_CAPTURE_SOURCES = {"provider_webhook", "provider_status_inquiry"}
TRUSTED_REFUND_SOURCES = {"provider_webhook"}


class PaymentsIntegration:
    """Confirms internal event references against Module 13's durable records."""

    def get_capture_outbox(self, event_id):
        outbox = PaymentEventOutbox.objects.filter(
            event_id=event_id, event_type="payment.captured"
        ).first()
        if outbox is None:
            raise DomainError(
                "Verified payment capture event was not found.",
                code="PAYMENT_EVENT_NOT_VERIFIED",
                status_code=404,
            )
        return outbox

    def validate_capture(self, outbox, *, for_update=False):
        payload = outbox.payload
        if (
            payload.get("event_id") != str(outbox.event_id)
            or payload.get("event_type") != "payment.captured"
            or payload.get("verified_source") not in TRUSTED_CAPTURE_SOURCES
        ):
            raise DomainError(
                "Payment capture event is not trusted.",
                code="PAYMENT_EVENT_NOT_VERIFIED",
                status_code=403,
            )
        attempts = PaymentAttempt.objects
        if for_update:
            attempts = attempts.select_for_update()
        attempt = attempts.filter(
            public_reference=payload.get("payment_attempt_reference", "")
        ).first()
        if attempt is None or attempt.status != "captured":
            raise DomainError(
                "Payment attempt is not confirmed as captured.",
                code="PAYMENT_EVENT_NOT_VERIFIED",
                status_code=409,
            )
        try:
            amount = Decimal(str(payload.get("amount")))
            event_id_value = UUID(str(payload.get("event_id")))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DomainError(
                "Payment capture event is malformed.", code="INVALID_PAYMENT_EVENT"
            ) from exc
        if (
            not amount.is_finite()
            or amount != attempt.amount
            or payload.get("currency") != attempt.currency
            or payload.get("order_reference") != attempt.order_reference
            or str(payload.get("customer_reference")) != str(attempt.customer_reference)
            or payload.get("provider_transaction_reference")
            != attempt.provider_transaction_reference
            or not attempt.provider_transaction_reference
            or event_id_value != outbox.event_id
        ):
            raise DomainError(
                "Payment capture facts do not match the captured attempt.",
                code="PAYMENT_EVENT_MISMATCH",
                status_code=409,
            )
        return outbox

    def load_capture(self, event_id):
        return self.validate_capture(self.get_capture_outbox(event_id))

    def load_refund(self, event_id):
        outbox = PaymentEventOutbox.objects.filter(
            event_id=event_id, event_type="refund.completed"
        ).first()
        if outbox is None:
            raise DomainError(
                "Confirmed refund event was not found.",
                code="REFUND_EVENT_NOT_VERIFIED",
                status_code=404,
            )
        payload = outbox.payload
        if (
            payload.get("event_id") != str(outbox.event_id)
            or payload.get("event_type") != "payment.refund_completed"
            or payload.get("verified_source") not in TRUSTED_REFUND_SOURCES
        ):
            raise DomainError(
                "Refund event is not trusted.",
                code="REFUND_EVENT_NOT_VERIFIED",
                status_code=403,
            )
        refund = Refund.objects.filter(
            refund_reference=outbox.aggregate_reference,
            status="completed",
        ).select_related("payment_attempt").first()
        if refund is None:
            raise DomainError(
                "Refund is not confirmed as completed.",
                code="REFUND_EVENT_NOT_VERIFIED",
                status_code=409,
            )
        try:
            amount = Decimal(str(payload.get("amount")))
            payload_event_id = UUID(str(payload.get("event_id")))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DomainError(
                "Refund event is malformed.", code="INVALID_REFUND_EVENT"
            ) from exc
        if (
            not amount.is_finite()
            or amount != refund.completed_amount
            or payload.get("currency") != refund.currency
            or payload.get("order_reference") != refund.order_reference
            or payload.get("payment_attempt_reference")
            != refund.payment_attempt.public_reference
            or payload_event_id != outbox.event_id
        ):
            raise DomainError(
                "Refund facts do not match the completed refund.",
                code="REFUND_EVENT_MISMATCH",
                status_code=409,
            )
        return outbox, refund
