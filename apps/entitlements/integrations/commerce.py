from decimal import Decimal, InvalidOperation

from apps.commerce.models import Order, OrderItem, OrderPaymentReference
from apps.common.exceptions import DomainError


class CommerceIntegration:
    """Read-only contract to authoritative Module 12 order data."""

    def resolve_paid_order(self, event, *, for_update=False):
        order_query = Order.objects
        if for_update:
            order_query = order_query.select_for_update()
        order = order_query.filter(order_reference=event.get("order_reference", "")).first()
        if not order:
            raise DomainError(
                "Paid order is not available yet.",
                code="ENTITLEMENT_ORDER_PENDING",
                status_code=409,
            )
        try:
            amount = Decimal(str(event.get("amount")))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DomainError(
                "Payment event amount is invalid.", code="INVALID_PAYMENT_EVENT"
            ) from exc
        if (
            not amount.is_finite()
            or amount != order.total_amount
            or str(event.get("currency") or "").upper() != order.currency
            or str(event.get("customer_reference") or "") != str(order.customer_id)
        ):
            raise DomainError(
                "Payment event does not match the Commerce order.",
                code="ENTITLEMENT_ORDER_MISMATCH",
                status_code=409,
            )
        if order.status != "paid":
            raise DomainError(
                "Commerce has not confirmed the paid order.",
                code="ENTITLEMENT_ORDER_PENDING",
                status_code=409,
            )
        payment_reference = OrderPaymentReference.objects.filter(
            order=order,
            payment_attempt_reference=event.get("payment_attempt_reference", ""),
            reference_status="captured",
        ).first()
        if payment_reference is None:
            raise DomainError(
                "Commerce payment projection is not confirmed.",
                code="ENTITLEMENT_ORDER_PENDING",
                status_code=409,
            )
        items_query = OrderItem.objects.filter(order=order).order_by("created_at", "id")
        if for_update:
            items_query = items_query.select_for_update()
        items = list(items_query)
        if not items:
            raise DomainError(
                "Paid order has no grantable items.",
                code="ENTITLEMENT_ORDER_ITEMS_MISSING",
                status_code=409,
            )
        if any(item.line_type != "resource" for item in items):
            raise DomainError(
                "Order contains an unsupported product mapping.",
                code="ENTITLEMENT_PRODUCT_MAPPING_UNSUPPORTED",
                status_code=409,
            )
        return order, items

    @staticmethod
    def resource_item_snapshot(item):
        return {
            "resource_id": item.resource_reference,
            "resource_version_id": item.resource_version_reference,
            "resource_title": item.resource_title_snapshot,
            "resource_format": item.resource_type_snapshot,
            "creator_display_name": item.creator_display_name_snapshot,
            "line_reference": item.line_reference,
        }
