import uuid
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings
from django.utils import timezone

from apps.commerce.integrations.configuration_adapter import ConfigurationAdapter
from apps.commerce.integrations.finance_adapter import FinanceAdapter
from apps.commerce.integrations.resource_adapter import ResourceAdapter, ResourceIneligible
from apps.commerce.models import PricingQuote
from apps.common.exceptions import DomainError


class PricingService:
    def __init__(self, resource_adapter=None, finance_adapter=None, configuration_adapter=None):
        self.resources = resource_adapter or ResourceAdapter()
        self.finance = finance_adapter or FinanceAdapter()
        self.configuration = configuration_adapter or ConfigurationAdapter()

    def create_quote(self, *, customer, resource_reference):
        try:
            snapshot = self.resources.get_purchase_snapshot(resource_reference)
        except ResourceIneligible as exc:
            raise DomainError(
                str(exc), code="RESOURCE_NOT_PURCHASABLE", status_code=409
            ) from exc

        supported = self.configuration.supported_currencies()
        if snapshot["currency"] not in supported:
            raise DomainError(
                "Resource currency is not supported for checkout.",
                code="UNSUPPORTED_CURRENCY",
                status_code=409,
            )
        try:
            amount = Decimal(snapshot["amount"])
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DomainError("Resource price is invalid.", code="INVALID_PRICE") from exc
        if not amount.is_finite() or amount <= 0:
            raise DomainError("Resource price is invalid.", code="INVALID_PRICE")

        amount = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        finance = self.finance.get_commission_policy_snapshot(
            resource_snapshot=snapshot, currency=snapshot["currency"]
        )
        now = timezone.now()
        lifetime = max(60, int(getattr(settings, "COMMERCE_QUOTE_TTL_SECONDS", 600)))
        return PricingQuote.objects.create(
            quote_reference="QTE" + uuid.uuid4().hex[:20].upper(),
            customer=customer,
            resource_reference=snapshot["resource_reference"],
            currency=snapshot["currency"],
            subtotal_amount=amount,
            discount_amount=Decimal("0.00"),
            total_amount=amount,
            pricing_snapshot={
                "resource": {
                    "reference": str(snapshot["resource_reference"]),
                    "version_reference": str(snapshot["resource_version_reference"]),
                    "title": snapshot["title"],
                    "resource_type": snapshot["resource_type"],
                    "owner_type": snapshot["owner_type"],
                    "owner_reference": str(snapshot["owner_reference"]),
                    "creator_reference": str(snapshot["creator_reference"] or ""),
                    "creator_display_name": snapshot["creator_display_name"],
                    "publisher_reference": str(snapshot["publisher_reference"] or ""),
                    "publisher_name": snapshot["publisher_name"],
                    "unit_price": str(amount),
                },
                "calculation": "resource_price_less_approved_discount",
            },
            finance_policy_reference=finance.get("policy_reference") or "",
            finance_policy_snapshot=finance,
            quoted_at=now,
            expires_at=now + timedelta(seconds=lifetime),
        )

    def current_resource_snapshot(self, reference, *, for_update=False):
        try:
            return self.resources.get_purchase_snapshot(reference, for_update=for_update)
        except ResourceIneligible as exc:
            raise DomainError(
                str(exc), code="RESOURCE_NOT_PURCHASABLE", status_code=409
            ) from exc
