import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import DomainConflictError, DomainError
from apps.payments.exceptions import PaymentProviderTimeout
from apps.payments.models import (
    ACTIVE_PAYMENT_STATUSES,
    PaymentAttempt,
    PaymentReconciliationException,
)
from apps.payments.services.payment_status_service import PaymentStatusService
from apps.payments.services.provider_registry_service import ProviderRegistryService

_ALLOWED_INQUIRY_STATUSES = {
    "pending",
    "requires_customer_action",
    "authorized",
    "processing",
    "captured",
    "failed",
    "expired",
    "cancelled",
    "reversed",
    "disputed",
}


class PaymentStatusInquiryService:
    def __init__(self, *, provider_service=None):
        self.providers = provider_service or ProviderRegistryService()

    def query(self, *, attempt_reference, customer_reference=None):
        attempt = self._reserve_inquiry(
            attempt_reference=attempt_reference,
            customer_reference=customer_reference,
        )
        adapter = self.providers.get_adapter(attempt.provider_account.provider)
        if not adapter.capabilities.status_inquiry_supported:
            raise DomainError(
                "Provider status inquiry is not configured.",
                code="PAYMENT_STATUS_UNKNOWN",
                status_code=503,
            )
        try:
            response = adapter.query_payment_status(
                attempt=attempt,
                account=attempt.provider_account,
                secret_resolver=self.providers.secret_resolver,
            )
        except PaymentProviderTimeout:
            self._mark_unresolved(attempt, "provider_status_timeout")
            return PaymentAttempt.objects.get(pk=attempt.pk)
        except Exception:
            self._mark_unresolved(attempt, "provider_status_unavailable")
            return PaymentAttempt.objects.get(pk=attempt.pk)
        return self._apply_response(attempt, response)

    @transaction.atomic
    def _reserve_inquiry(self, *, attempt_reference, customer_reference):
        attempt = (
            PaymentAttempt.objects.select_for_update()
            .select_related("provider_account", "provider_account__provider")
            .filter(public_reference=attempt_reference)
            .first()
        )
        if attempt is None:
            raise DomainError("Payment attempt was not found.", code="NOT_FOUND", status_code=404)
        if customer_reference is not None and str(attempt.customer_reference) != str(
            customer_reference
        ):
            raise DomainError("Payment attempt was not found.", code="NOT_FOUND", status_code=404)
        if attempt.status not in ACTIVE_PAYMENT_STATUSES and not attempt.reconciliation_required:
            return attempt
        limit = max(5, int(getattr(settings, "PAYMENTS_STATUS_INQUIRY_MIN_INTERVAL_SECONDS", 30)))
        if (
            attempt.last_status_inquiry_at
            and (timezone.now() - attempt.last_status_inquiry_at).total_seconds() < limit
        ):
            raise DomainConflictError("Payment status was queried recently.")
        attempt.last_status_inquiry_at = timezone.now()
        attempt.save(update_fields=("last_status_inquiry_at", "updated_at"))
        return attempt

    def _apply_response(self, attempt, response):
        if not isinstance(response, dict):
            self._mark_unresolved(attempt, "provider_status_response_invalid")
            return PaymentAttempt.objects.get(pk=attempt.pk)
        status = str(response.get("status") or "")
        if status not in _ALLOWED_INQUIRY_STATUSES:
            self._mark_unresolved(attempt, "provider_status_unknown")
            return PaymentAttempt.objects.get(pk=attempt.pk)
        try:
            if isinstance(response.get("amount"), float):
                raise InvalidOperation
            amount = Decimal(str(response["amount"]))
        except (KeyError, InvalidOperation, TypeError, ValueError):
            self._mark_unresolved(attempt, "provider_status_amount_missing")
            return PaymentAttempt.objects.get(pk=attempt.pk)
        currency = str(response.get("currency") or "").upper()
        merchant = str(response.get("merchant_reference") or "")
        if (
            not amount.is_finite()
            or amount != attempt.amount
            or currency != attempt.currency
            or merchant != attempt.provider_account.merchant_reference
        ):
            with transaction.atomic():
                locked = PaymentAttempt.objects.select_for_update().get(pk=attempt.pk)
                locked.reconciliation_required = True
                locked.save(update_fields=("reconciliation_required", "updated_at"))
                PaymentReconciliationException.objects.create(
                    payment_attempt=locked,
                    provider_transaction_reference=str(
                        response.get("provider_transaction_reference") or ""
                    )[:180],
                    exception_type=(
                        "amount_mismatch"
                        if amount != attempt.amount
                        else "currency_mismatch"
                        if currency != attempt.currency
                        else "merchant_mismatch"
                    ),
                    amount=amount if amount.is_finite() else None,
                    currency=currency,
                )
            return PaymentAttempt.objects.get(pk=attempt.pk)

        occurred_at = response.get("occurred_at") or timezone.now()
        if isinstance(occurred_at, str):
            from django.utils.dateparse import parse_datetime

            occurred_at = parse_datetime(occurred_at)
        if not isinstance(occurred_at, datetime) or timezone.is_naive(occurred_at):
            self._mark_unresolved(attempt, "provider_status_timestamp_invalid")
            return PaymentAttempt.objects.get(pk=attempt.pk)
        provider_reference = str(response.get("provider_transaction_reference") or "")
        if status == "captured" and not provider_reference:
            self._mark_unresolved(attempt, "provider_status_reference_missing")
            return PaymentAttempt.objects.get(pk=attempt.pk)
        source_reference = f"inquiry:{uuid.uuid4()}"
        with transaction.atomic():
            locked = PaymentAttempt.objects.select_for_update().get(pk=attempt.pk)
            latest_history = locked.status_history.order_by("-occurred_at").first()
            if latest_history and occurred_at < latest_history.occurred_at:
                locked.reconciliation_required = True
                locked.save(update_fields=("reconciliation_required", "updated_at"))
                return locked
            previous_status = locked.status
            if status == "captured":
                from apps.payments.models import ProviderTransaction

                if (
                    previous_status == "captured"
                    and locked.provider_transaction_reference != provider_reference
                ):
                    locked.reconciliation_required = True
                    locked.save(update_fields=("reconciliation_required", "updated_at"))
                    PaymentReconciliationException.objects.create(
                        payment_attempt=locked,
                        provider_transaction_reference=provider_reference,
                        exception_type="duplicate_provider_transaction",
                        amount=amount,
                        currency=currency,
                    )
                    return locked
                provider_transaction, created = ProviderTransaction.objects.get_or_create(
                    provider_account=locked.provider_account,
                    provider_transaction_reference=provider_reference,
                    defaults={
                        "payment_attempt": locked,
                        "merchant_reference": merchant,
                        "provider_status": status,
                        "amount": amount,
                        "currency": currency,
                        "last_verified_at": timezone.now(),
                        "safe_metadata": response.get("safe_metadata") or {},
                    },
                )
                if not created and provider_transaction.payment_attempt_id != locked.pk:
                    locked.reconciliation_required = True
                    locked.save(update_fields=("reconciliation_required", "updated_at"))
                    PaymentReconciliationException.objects.create(
                        payment_attempt=locked,
                        provider_transaction_reference=provider_reference,
                        exception_type="duplicate_provider_transaction",
                        amount=amount,
                        currency=currency,
                    )
                    return locked
            updated = PaymentStatusService().transition(
                attempt_reference=locked.public_reference,
                new_status=status,
                source="provider_status_inquiry",
                source_event_reference=source_reference,
                reason_code=str(response.get("reason_code") or "")[:100],
                occurred_at=occurred_at,
                safe_metadata=response.get("safe_metadata") or {},
            )
            if updated.status != status:
                locked.reconciliation_required = True
                locked.save(update_fields=("reconciliation_required", "updated_at"))
                PaymentReconciliationException.objects.create(
                    payment_attempt=locked,
                    provider_transaction_reference=provider_reference,
                    exception_type="status_mismatch",
                    amount=locked.amount,
                    currency=locked.currency,
                )
                return locked
            if status == "captured" and updated.status == "captured":
                locked.provider_transaction_reference = provider_reference
                locked.save(
                    update_fields=("provider_transaction_reference", "updated_at")
                )
            if (
                previous_status != status
                and status in {"captured", "failed", "disputed"}
                and updated.status == status
            ):
                PaymentStatusService().publish_canonical_event(
                    attempt=updated,
                    event_type=f"payment.{status}",
                    source_reference=source_reference,
                    provider_reference=provider_reference,
                    occurred_at=occurred_at,
                    verified_source="provider_status_inquiry",
                )
            return updated

    @staticmethod
    def _mark_unresolved(attempt, failure_code):
        PaymentAttempt.objects.filter(pk=attempt.pk).update(
            reconciliation_required=True,
            failure_code=failure_code,
            safe_failure_message="Your payment is being confirmed. Do not pay again yet.",
        )
