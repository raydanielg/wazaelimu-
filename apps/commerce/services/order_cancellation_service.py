from django.db import transaction
from django.utils import timezone

from apps.commerce.models import Order, OrderStatusHistory
from apps.commerce.services.event_service import CommerceEventService
from apps.common.exceptions import DomainConflictError, DomainError


class OrderCancellationService:
    @transaction.atomic
    def cancel_checkout(self, *, customer, session):
        if session.customer_id != customer.pk:
            raise DomainError("Checkout was not found.", code="NOT_FOUND", status_code=404)
        order = Order.objects.select_for_update().filter(checkout_session=session).first()
        if order:
            if order.status != "draft":
                raise DomainConflictError("This order cannot be cancelled.")
            old_status = order.status
            order.status = "cancelled"
            order.cancelled_at = timezone.now()
            order.save(update_fields=("status", "cancelled_at", "updated_at"))
            OrderStatusHistory.objects.create(
                order=order,
                previous_status=old_status,
                new_status="cancelled",
                transition_reason="customer_cancelled",
                actor_type="customer",
                actor_reference=str(customer.pk),
                occurred_at=timezone.now(),
            )
            CommerceEventService().record(
                event_type="commerce.order.cancelled",
                idempotency_key=f"order-cancelled:{order.order_reference}",
                order=order,
                payload={"order_reference": order.order_reference},
            )
        session.status = "cancelled"
        session.save(update_fields=("status", "updated_at"))
        return order
