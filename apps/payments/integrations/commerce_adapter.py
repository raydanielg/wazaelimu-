from decimal import Decimal, InvalidOperation

from apps.commerce.models import Order
from apps.common.exceptions import DomainConflictError, DomainError


class CommerceAdapter:
    """Narrow boundary to Commerce-owned order records and projection service."""

    @staticmethod
    def get_order(order_reference, *, for_update=False):
        query = Order.objects
        if for_update:
            query = query.select_for_update()
        order = query.filter(order_reference=order_reference).first()
        if not order:
            raise DomainError("Commerce order was not found.", code="PAYMENT_ORDER_NOT_ELIGIBLE", status_code=404)
        return order

    def validate_payment_request(
        self, *, order_reference, customer_reference, amount, currency, for_update=False
    ):
        order = self.get_order(order_reference, for_update=for_update)
        try:
            requested_amount = Decimal(str(amount))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DomainError("Payment amount is invalid.", code="PAYMENT_AMOUNT_INVALID") from exc
        if not requested_amount.is_finite() or requested_amount <= 0:
            raise DomainError("Payment amount is invalid.", code="PAYMENT_AMOUNT_INVALID")
        if str(order.customer_id) != str(customer_reference):
            raise DomainError("Payment order does not belong to this customer.", code="PAYMENT_ORDER_NOT_ELIGIBLE", status_code=403)
        if order.status != "pending_payment":
            raise DomainConflictError("Order is not pending payment.")
        if requested_amount != order.total_amount:
            raise DomainError("Payment amount does not match the order.", code="PAYMENT_AMOUNT_INVALID")
        normalized_currency = str(currency or "").upper()
        if normalized_currency != order.currency:
            raise DomainError("Payment currency does not match the order.", code="PAYMENT_CURRENCY_UNSUPPORTED")
        return order

    @staticmethod
    def project_verified_event(event):
        from apps.commerce.services.order_status_service import OrderStatusService

        return OrderStatusService().process_verified_payment_event(event)
