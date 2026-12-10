import uuid

from django.db import transaction
from django.utils import timezone

from apps.commerce.models import Receipt
from apps.commerce.services.event_service import CommerceEventService
from apps.common.exceptions import DomainConflictError


class ReceiptService:
    @transaction.atomic
    def issue(self, order):
        if order.status not in {"paid", "partially_refunded", "refunded"}:
            raise DomainConflictError("Receipt is available only after verified payment.")
        receipt, created = Receipt.objects.get_or_create(
            order=order,
            defaults={
                "receipt_reference": "RCT" + uuid.uuid4().hex[:20].upper(),
                "receipt_number": "WE-" + timezone.now().strftime("%Y%m%d") + "-" + uuid.uuid4().hex[:10].upper(),
                "customer_snapshot": order.customer_snapshot,
                "item_snapshot": [
                    {
                        "line_reference": item.line_reference,
                        "resource_title": item.resource_title_snapshot,
                        "creator": item.creator_display_name_snapshot,
                        "quantity": item.quantity,
                        "unit_price": str(item.final_unit_price),
                        "currency": item.currency,
                    }
                    for item in order.items.all()
                ],
                "subtotal_amount": order.subtotal_amount,
                "discount_amount": order.discount_amount,
                "total_amount": order.total_amount,
                "currency": order.currency,
                "issued_at": timezone.now(),
            },
        )
        if created:
            CommerceEventService().record(
                event_type="commerce.receipt.issued",
                idempotency_key=f"receipt-issued:{receipt.receipt_reference}",
                order=order,
                payload={
                    "order_reference": order.order_reference,
                    "receipt_reference": receipt.receipt_reference,
                },
            )
        return receipt
