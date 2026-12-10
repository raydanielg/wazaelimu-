import uuid
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.commerce.integrations.audit_adapter import AuditAdapter
from apps.commerce.integrations.configuration_adapter import ConfigurationAdapter
from apps.commerce.models import (
    CheckoutSession,
    CommerceOutboxEvent,
    Order,
    OrderItem,
    OrderStatusHistory,
)
from apps.commerce.services.pricing_service import PricingService
from apps.common.exceptions import DomainConflictError, DomainError
from apps.core.middleware.request_context_middleware import get_correlation_id


class OrderCreationService:
    def __init__(
        self, pricing_service=None, audit_adapter=None, configuration_adapter=None
    ):
        self.pricing = pricing_service or PricingService()
        self.audit = audit_adapter or AuditAdapter()
        self.configuration = configuration_adapter or ConfigurationAdapter()

    @transaction.atomic
    def confirm(self, *, customer, session_reference, actor=None):
        if not self.configuration.checkout_enabled():
            raise DomainError(
                "Commerce checkout is not enabled.",
                code="CHECKOUT_DISABLED",
                status_code=503,
            )
        session = (
            CheckoutSession.objects.select_for_update()
            .select_related("quote")
            .filter(customer=customer, public_reference=session_reference)
            .first()
        )
        if not session:
            raise DomainError("Checkout was not found.", code="NOT_FOUND", status_code=404)
        existing = Order.objects.filter(checkout_session=session).first()
        if existing:
            return existing
        now = timezone.now()
        if session.status != "quoted" or not session.quote_id:
            raise DomainConflictError("Checkout does not have a valid quote.")
        if session.expires_at <= now:
            session.status = "expired"
            session.save(update_fields=("status", "updated_at"))
            raise DomainConflictError("Checkout has expired.")

        quote = session.quote.__class__.objects.select_for_update().get(pk=session.quote_id)
        if quote.customer_id != customer.pk or quote.resource_reference != session.resource_reference:
            raise DomainConflictError("Quote does not match this checkout.")
        if quote.status != "quoted" or quote.expires_at <= now:
            raise DomainConflictError("Quote has expired; request a new quote.")

        current = self.pricing.current_resource_snapshot(
            session.resource_reference, for_update=True
        )
        if (
            current["currency"] != quote.currency
            or Decimal(current["amount"]) != quote.subtotal_amount
            or str(current["resource_version_reference"])
            != quote.pricing_snapshot["resource"]["version_reference"]
        ):
            quote.status = "superseded"
            quote.save(update_fields=("status", "updated_at"))
            raise DomainConflictError("Price or resource version changed; confirm a new quote.")

        reference = "ORD" + uuid.uuid4().hex[:20].upper()
        customer_snapshot = {
            "customer_reference": str(customer.pk),
            "display_name": getattr(customer, "display_name", "") or "",
        }
        order = Order(
            order_reference=reference,
            customer=customer,
            checkout_session=session,
            quote=quote,
            currency=quote.currency,
            subtotal_amount=quote.subtotal_amount,
            discount_amount=quote.discount_amount,
            total_amount=quote.total_amount,
            status="draft",
            customer_snapshot=customer_snapshot,
            placed_at=now,
        )
        order.full_clean()
        order.save()

        product = quote.pricing_snapshot["resource"]
        original_price = Decimal(product["unit_price"])
        item = OrderItem(
            order=order,
            line_reference="LIN" + uuid.uuid4().hex[:20].upper(),
            resource_reference=session.resource_reference,
            resource_version_reference=current["resource_version_reference"],
            resource_title_snapshot=product["title"],
            resource_type_snapshot=product["resource_type"],
            owner_type_snapshot=product["owner_type"],
            owner_reference=current["owner_reference"],
            creator_reference=current["creator_reference"],
            creator_display_name_snapshot=product["creator_display_name"],
            publisher_reference=current["publisher_reference"],
            publisher_name_snapshot=product["publisher_name"],
            original_unit_price=original_price,
            discount_amount=quote.discount_amount,
            final_unit_price=quote.total_amount,
            line_subtotal=quote.total_amount,
            currency=quote.currency,
            pricing_snapshot=quote.pricing_snapshot,
            commission_policy_reference=quote.finance_policy_reference,
            commission_policy_snapshot=quote.finance_policy_snapshot,
        )
        item.full_clean()
        item.save()

        correlation_id = get_correlation_id() or ""
        OrderStatusHistory.objects.create(
            order=order,
            previous_status="",
            new_status="draft",
            transition_reason="order_created",
            actor_type="customer",
            actor_reference=str(customer.pk),
            correlation_id=correlation_id,
            occurred_at=now,
        )
        order.status = "pending_payment"
        order.pending_payment_at = now
        order.save(update_fields=("status", "pending_payment_at", "updated_at"))
        OrderStatusHistory.objects.create(
            order=order,
            previous_status="draft",
            new_status="pending_payment",
            transition_reason="awaiting_payment_initiation",
            actor_type="customer",
            actor_reference=str(customer.pk),
            correlation_id=correlation_id,
            occurred_at=now,
        )
        quote.status = "confirmed"
        quote.confirmed_at = now
        quote.save(update_fields=("status", "confirmed_at", "updated_at"))
        session.status = "order_created"
        session.confirmed_at = now
        session.save(update_fields=("status", "confirmed_at", "updated_at"))
        self._outbox(
            order=order,
            event_type="commerce.order.created",
            idempotency_key=f"order-created:{order.order_reference}",
            payload={"order_reference": order.order_reference, "status": order.status},
            correlation_id=correlation_id,
        )
        self._outbox(
            order=order,
            event_type="commerce.quote.confirmed",
            idempotency_key=f"quote-confirmed:{quote.quote_reference}",
            payload={
                "order_reference": order.order_reference,
                "quote_reference": quote.quote_reference,
            },
            correlation_id=correlation_id,
        )
        self._outbox(
            order=order,
            event_type="commerce.payment.initiation_requested",
            idempotency_key=f"payment-init:{order.order_reference}",
            payload={
                "order_reference": order.order_reference,
                "customer_reference": str(customer.pk),
                "amount": str(order.total_amount),
                "currency": order.currency,
                "idempotency_key": f"payment-init:{order.order_reference}",
            },
            correlation_id=correlation_id,
        )
        self.audit.record(
            action="commerce.order.created",
            order=order,
            actor=actor or customer,
            metadata={"status": order.status, "currency": order.currency},
            correlation_id=correlation_id,
        )
        return order

    @staticmethod
    def _outbox(*, order, event_type, idempotency_key, payload, correlation_id):
        return CommerceOutboxEvent.objects.create(
            event_type=event_type,
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
            order=order,
            payload=payload,
            occurred_at=timezone.now(),
        )
