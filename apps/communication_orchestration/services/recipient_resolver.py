from apps.commerce.models import Order
from apps.identity.models import User
from apps.payments.models import PaymentAttempt, Refund


class CommunicationRecipientResolver:
    def resolve(self, *, source_module, event_type, payload):
        if source_module != "payments":
            return None
        contract = self._payment_contract(event_type)
        if not contract:
            return None

        if contract["recipient_strategy"] == "refund_order_customer":
            refund_reference = payload.get("refund_reference") or payload.get(
                "aggregate_reference"
            )
            refund = Refund.objects.select_related("payment_attempt").filter(
                refund_reference=refund_reference, status="completed"
            ).first()
            if not refund:
                return None
            attempt = refund.payment_attempt
        else:
            attempt_reference = payload.get("payment_attempt_reference") or payload.get(
                "aggregate_reference"
            )
            attempt = PaymentAttempt.objects.filter(
                public_reference=attempt_reference,
                status=contract["required_payment_status"],
            ).first()
            if not attempt:
                return None

        order = Order.objects.filter(
            order_reference=attempt.order_reference,
            customer_id=attempt.customer_reference,
        ).first()
        if not order:
            return None
        if event_type == "payment.captured" and (
            order.paid_at is None or order.status != "paid"
        ):
            return None
        if event_type == "payment.failed" and order.paid_at is not None:
            return None
        recipient = User.objects.filter(pk=order.customer_id).first()
        if not recipient:
            return None

        amount = (
            refund.completed_amount
            if contract["recipient_strategy"] == "refund_order_customer"
            else order.total_amount
        )
        context = {
            "order_reference": order.order_reference,
            "currency": order.currency,
            "amount_display": f"{amount} {order.currency}",
        }
        return {"recipient": recipient, "safe_context": context}

    @staticmethod
    def _payment_contract(event_type):
        from apps.communication_orchestration.services.event_catalog import (
            TRUSTED_PAYMENT_EVENTS,
        )

        return TRUSTED_PAYMENT_EVENTS.get(event_type)
