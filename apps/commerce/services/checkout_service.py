import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.commerce.integrations.configuration_adapter import ConfigurationAdapter
from apps.commerce.models import CheckoutSession
from apps.commerce.services.event_service import CommerceEventService
from apps.commerce.services.pricing_service import PricingService
from apps.common.exceptions import DomainConflictError, DomainError


class CheckoutService:
    def __init__(self, pricing_service=None, configuration_adapter=None):
        self.pricing = pricing_service or PricingService()
        self.configuration = configuration_adapter or ConfigurationAdapter()

    def require_enabled(self):
        if not self.configuration.checkout_enabled():
            raise DomainError(
                "Commerce checkout is not enabled.",
                code="CHECKOUT_DISABLED",
                status_code=503,
            )

    @transaction.atomic
    def create(self, *, customer, resource_reference, idempotency_key):
        self.require_enabled()
        key = (idempotency_key or "").strip()
        if not key or len(key) > 128:
            raise DomainError(
                "A valid idempotency key is required.", code="IDEMPOTENCY_KEY_REQUIRED"
            )
        try:
            reference = uuid.UUID(str(resource_reference))
        except (TypeError, ValueError, AttributeError) as exc:
            raise DomainError("Invalid resource reference.", code="INVALID_RESOURCE") from exc
        session, created = CheckoutSession.objects.get_or_create(
            customer=customer,
            idempotency_key=key,
            defaults={
                "public_reference": "CHK" + uuid.uuid4().hex[:20].upper(),
                "resource_reference": reference,
                "expires_at": timezone.now()
                + timedelta(
                    seconds=max(
                        60, int(getattr(settings, "COMMERCE_CHECKOUT_TTL_SECONDS", 1800))
                    )
                ),
            },
        )
        if not created:
            if session.resource_reference != reference:
                raise DomainConflictError(
                    "Idempotency key was already used for another resource."
                )
            if session.quote_id:
                return session

        CommerceEventService().record(
            event_type="commerce.checkout.created",
            idempotency_key=f"checkout-created:{session.public_reference}",
            payload={
                "checkout_reference": session.public_reference,
                "customer_reference": str(customer.pk),
                "resource_reference": str(reference),
            },
        )
        quote = self.pricing.create_quote(
            customer=customer, resource_reference=reference
        )
        session.quote = quote
        session.status = "quoted"
        session.save(update_fields=("quote", "status", "updated_at"))
        CommerceEventService().record(
            event_type="commerce.quote.created",
            idempotency_key=f"quote-created:{quote.quote_reference}",
            payload={
                "checkout_reference": session.public_reference,
                "quote_reference": quote.quote_reference,
                "currency": quote.currency,
                "total_amount": str(quote.total_amount),
            },
        )
        return session

    @transaction.atomic
    def refresh_quote(self, *, customer, session_reference):
        self.require_enabled()
        session = CheckoutSession.objects.select_for_update().filter(
            customer=customer, public_reference=session_reference
        ).first()
        if not session:
            raise DomainError("Checkout was not found.", code="NOT_FOUND", status_code=404)
        if session.status in {"cancelled", "order_created", "failed"}:
            raise DomainConflictError("Checkout cannot be quoted in its current state.")
        if session.expires_at <= timezone.now():
            session.status = "expired"
            session.save(update_fields=("status", "updated_at"))
            raise DomainConflictError("Checkout has expired.")
        if session.quote_id and session.quote.status == "quoted":
            current = self.pricing.current_resource_snapshot(session.resource_reference)
            if (
                session.quote.expires_at > timezone.now()
                and current["currency"] == session.quote.currency
                and current["amount"] == session.quote.subtotal_amount
                and str(current["resource_version_reference"])
                == session.quote.pricing_snapshot["resource"]["version_reference"]
            ):
                return session
        quote = self.pricing.create_quote(
            customer=customer, resource_reference=session.resource_reference
        )
        if session.quote_id and session.quote.status == "quoted":
            session.quote.status = "superseded"
            session.quote.save(update_fields=("status", "updated_at"))
        session.quote = quote
        session.status = "quoted"
        session.save(update_fields=("quote", "status", "updated_at"))
        CommerceEventService().record(
            event_type="commerce.quote.created",
            idempotency_key=f"quote-created:{quote.quote_reference}",
            payload={
                "checkout_reference": session.public_reference,
                "quote_reference": quote.quote_reference,
                "currency": quote.currency,
                "total_amount": str(quote.total_amount),
            },
        )
        return session
