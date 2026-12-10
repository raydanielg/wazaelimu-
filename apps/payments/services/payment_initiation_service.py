import uuid
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import DomainConflictError, DomainError
from apps.core.middleware.request_context_middleware import get_correlation_id
from apps.payments.adapters.base import AdapterCapabilities
from apps.payments.exceptions import PaymentProviderError, PaymentProviderTimeout
from apps.payments.integrations.audit_adapter import PaymentAuditAdapter
from apps.payments.integrations.commerce_adapter import CommerceAdapter
from apps.payments.integrations.secret_resolver import EnvironmentSecretResolver
from apps.payments.models import (
    ACTIVE_PAYMENT_STATUSES,
    PaymentAttempt,
    PaymentMethodDefinition,
    PaymentStatusHistory,
    ProviderTransaction,
)
from apps.payments.services.payment_status_service import PaymentStatusService
from apps.payments.services.provider_registry_service import ProviderRegistryService
from apps.payments.services.security import safe_json


class PaymentInitiationService:
    def __init__(
        self,
        *,
        commerce_adapter=None,
        provider_service=None,
        secret_resolver=None,
    ):
        self.commerce = commerce_adapter or CommerceAdapter()
        self.providers = provider_service or ProviderRegistryService()
        self.secret_resolver = secret_resolver or EnvironmentSecretResolver()

    def initiate(
        self,
        *,
        order_reference,
        customer_reference,
        amount,
        currency,
        payment_method_reference,
        idempotency_key,
        correlation_id="",
    ):
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 128:
            raise DomainError("A valid idempotency key is required.", code="PAYMENT_IDEMPOTENCY_REQUIRED")
        try:
            amount_value = Decimal(str(amount))
            method_id = uuid.UUID(str(payment_method_reference))
            customer_id = uuid.UUID(str(customer_reference))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DomainError("Payment request is invalid.", code="PAYMENT_AMOUNT_INVALID") from exc
        if not amount_value.is_finite() or amount_value <= 0:
            raise DomainError("Payment amount is invalid.", code="PAYMENT_AMOUNT_INVALID")
        currency = str(currency or "").upper()
        if len(currency) != 3:
            raise DomainError("Payment currency is invalid.", code="PAYMENT_CURRENCY_UNSUPPORTED")

        method = (
            PaymentMethodDefinition.objects.select_related(
                "provider_account", "provider_account__provider"
            )
            .filter(pk=method_id, status="active", provider_account__status="active")
            .first()
        )
        if method is None:
            raise DomainError(
                "Payment method is unavailable.", code="PAYMENT_METHOD_DISABLED", status_code=400
            )
        account = method.provider_account
        provider = account.provider
        if account.environment != provider.environment or account.last_verified_at is None:
            raise DomainError(
                "Payment provider account configuration is not verified.",
                code="PAYMENT_CONFIGURATION_INVALID",
                status_code=503,
            )
        if currency not in {str(code).upper() for code in method.currency_codes}:
            raise DomainError(
                "Payment method does not support this currency.",
                code="PAYMENT_CURRENCY_UNSUPPORTED",
            )
        if method.minimum_amount is not None and amount_value < method.minimum_amount:
            raise DomainError("Payment amount is below provider minimum.", code="PAYMENT_AMOUNT_INVALID")
        if method.maximum_amount is not None and amount_value > method.maximum_amount:
            raise DomainError("Payment amount exceeds provider maximum.", code="PAYMENT_AMOUNT_INVALID")

        adapter = self.providers.get_adapter(provider)
        capabilities = getattr(adapter, "capabilities", AdapterCapabilities())
        if not capabilities.payment_initiation_supported:
            raise DomainError(
                "Provider payment initiation is not configured.",
                code="PAYMENT_PROVIDER_UNAVAILABLE",
                status_code=503,
            )
        if (
            not capabilities.supported_payment_methods
            or method.method_code not in capabilities.supported_payment_methods
        ):
            raise DomainError(
                "Provider does not support this payment method.",
                code="PAYMENT_METHOD_DISABLED",
            )
        if (
            not capabilities.supported_currencies
            or currency not in capabilities.supported_currencies
        ):
            raise DomainError(
                "Provider does not support this currency.",
                code="PAYMENT_CURRENCY_UNSUPPORTED",
            )

        attempt, created = self._persist_attempt(
            order_reference=order_reference,
            customer_reference=customer_id,
            amount=amount_value,
            currency=currency,
            method=method,
            idempotency_key=key,
            correlation_id=correlation_id or get_correlation_id() or "",
        )
        if not created:
            return attempt

        try:
            response = adapter.create_payment(
                attempt=attempt,
                account=account,
                secret_resolver=self.secret_resolver,
            )
        except PaymentProviderTimeout:
            return self._mark_ambiguous(attempt, "PAYMENT_PROVIDER_TIMEOUT")
        except PaymentProviderError as exc:
            if exc.details.get("retryable", True):
                return self._mark_ambiguous(attempt, exc.code)
            return self._mark_failed(attempt, exc.code, "Provider rejected payment initiation.")
        except Exception:
            # Unexpected adapter errors remain ambiguous: a provider may have accepted the request.
            return self._mark_ambiguous(attempt, "PAYMENT_PROVIDER_RESPONSE_UNKNOWN")

        return self._record_provider_response(attempt, response)

    @transaction.atomic
    def _persist_attempt(
        self,
        *,
        order_reference,
        customer_reference,
        amount,
        currency,
        method,
        idempotency_key,
        correlation_id,
    ):
        account = method.provider_account
        existing = PaymentAttempt.objects.filter(
            provider_account=account, idempotency_key=idempotency_key
        ).first()
        if existing:
            self._validate_existing_attempt(
                existing,
                order_reference=order_reference,
                customer_reference=customer_reference,
                amount=amount,
                currency=currency,
                method=method,
            )
            return existing, False
        order = self.commerce.validate_payment_request(
            order_reference=order_reference,
            customer_reference=customer_reference,
            amount=amount,
            currency=currency,
            for_update=True,
        )
        existing = PaymentAttempt.objects.filter(
            provider_account=account, idempotency_key=idempotency_key
        ).first()
        if existing:
            self._validate_existing_attempt(
                existing,
                order_reference=order_reference,
                customer_reference=customer_reference,
                amount=amount,
                currency=currency,
                method=method,
            )
            return existing, False

        if PaymentAttempt.objects.filter(
            order_reference=order.order_reference, status__in=ACTIVE_PAYMENT_STATUSES
        ).exists():
            raise DomainConflictError(
                "An unresolved payment attempt already exists for this order."
            )
        sequence = (
            PaymentAttempt.objects.filter(order_reference=order.order_reference)
            .order_by("-attempt_sequence")
            .values_list("attempt_sequence", flat=True)
            .first()
            or 0
        ) + 1
        attempt = PaymentAttempt.objects.create(
            public_reference="PAY" + uuid.uuid4().hex[:24].upper(),
            order_reference=order.order_reference,
            customer_reference=customer_reference,
            provider_account=account,
            payment_method=method,
            attempt_sequence=sequence,
            amount=amount,
            currency=currency,
            status="created",
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
        )
        PaymentStatusHistory.objects.create(
            payment_attempt=attempt,
            previous_status="",
            new_status="created",
            source="internal_service",
            reason_code="payment_attempt_created",
            occurred_at=timezone.now(),
            correlation_id=correlation_id,
        )
        PaymentStatusService().transition(
            attempt_reference=attempt.public_reference,
            new_status="initiating",
            source="internal_service",
            reason_code="provider_request_persisted",
            occurred_at=timezone.now(),
        )
        from apps.commerce.services.order_status_service import OrderStatusService

        OrderStatusService().record_payment_attempt(
            order_reference=order.order_reference,
            payment_attempt_reference=attempt.public_reference,
        )
        PaymentAuditAdapter().record(
            action="payments.attempt.created",
            object_type="payment_attempt",
            object_id=attempt.public_reference,
            actor=None,
            metadata={
                "order_reference": order.order_reference,
                "amount": str(amount),
                "currency": currency,
                "provider_code": account.provider.code,
            },
            correlation_id=correlation_id,
        )
        return attempt, True

    @staticmethod
    def _validate_existing_attempt(
        attempt, *, order_reference, customer_reference, amount, currency, method
    ):
        if (
            attempt.order_reference != order_reference
            or attempt.customer_reference != customer_reference
            or attempt.amount != amount
            or attempt.currency != currency
            or attempt.payment_method_id != method.pk
        ):
            raise DomainConflictError(
                "Idempotency key was already used for a different payment."
            )

    def _record_provider_response(self, attempt, response):
        if not isinstance(response, dict):
            return self._mark_ambiguous(attempt, "PAYMENT_PROVIDER_RESPONSE_INVALID")
        provider_reference = str(response.get("provider_transaction_reference") or "")[:180]
        target_status = str(response.get("status") or "pending")
        if target_status == "failed" and not response.get("definitive", False):
            target_status = "pending"
        allowed = {
            "pending",
            "requires_customer_action",
            "authorized",
            "processing",
            "failed",
            "expired",
            "cancelled",
        }
        # Initiation responses do not independently prove capture; query or verified webhook is required.
        if target_status == "captured":
            target_status = "pending"
            response = {**response, "reconciliation_required": True}
        if target_status not in allowed:
            return self._mark_ambiguous(attempt, "PAYMENT_PROVIDER_RESPONSE_INVALID")
        amount = response.get("amount")
        currency = str(response.get("currency") or attempt.currency).upper()
        merchant_reference = str(
            response.get("merchant_reference") or attempt.provider_account.merchant_reference
        )
        try:
            amount_mismatch = amount is not None and Decimal(str(amount)) != attempt.amount
        except (InvalidOperation, TypeError, ValueError):
            amount_mismatch = True
        if (
            amount_mismatch
            or currency != attempt.currency
            or merchant_reference != attempt.provider_account.merchant_reference
        ):
            with transaction.atomic():
                locked = PaymentAttempt.objects.select_for_update().get(pk=attempt.pk)
                locked.reconciliation_required = True
                locked.failure_code = (
                    "PAYMENT_AMOUNT_MISMATCH"
                    if amount_mismatch
                    else "PAYMENT_CURRENCY_MISMATCH"
                    if currency != attempt.currency
                    else "PAYMENT_MERCHANT_MISMATCH"
                )
                locked.save(
                    update_fields=("reconciliation_required", "failure_code", "updated_at")
                )
                from apps.payments.models import PaymentReconciliationException

                PaymentReconciliationException.objects.create(
                    payment_attempt=locked,
                    provider_transaction_reference=provider_reference,
                    exception_type=(
                        "amount_mismatch"
                        if amount_mismatch
                        else "currency_mismatch"
                        if currency != attempt.currency
                        else "merchant_mismatch"
                    ),
                    amount=Decimal(str(amount)) if amount is not None and not amount_mismatch else None,
                    currency=currency,
                )
            return PaymentAttempt.objects.get(pk=attempt.pk)
        safe_action = self._safe_customer_action(response.get("customer_action") or {})
        occurred_at = timezone.now()
        with transaction.atomic():
            locked = PaymentAttempt.objects.select_for_update().get(pk=attempt.pk)
            if provider_reference:
                provider_transaction, created = ProviderTransaction.objects.get_or_create(
                    provider_account=locked.provider_account,
                    provider_transaction_reference=provider_reference,
                    defaults={
                        "payment_attempt": locked,
                        "merchant_reference": locked.provider_account.merchant_reference,
                        "provider_status": target_status,
                        "amount": locked.amount,
                        "currency": locked.currency,
                        "last_verified_at": occurred_at,
                        "safe_metadata": safe_json(response.get("safe_metadata") or {}),
                    },
                )
                if not created and provider_transaction.payment_attempt_id != locked.pk:
                    locked.reconciliation_required = True
                    locked.save(update_fields=("reconciliation_required", "updated_at"))
                    return locked
                locked.provider_transaction_reference = provider_reference
            locked.customer_action = safe_action
            if response.get("provider_expiry_at"):
                locked.provider_expiry_at = response["provider_expiry_at"]
            if response.get("reconciliation_required"):
                locked.reconciliation_required = True
            locked.save(
                update_fields=(
                    "provider_transaction_reference",
                    "customer_action",
                    "provider_expiry_at",
                    "reconciliation_required",
                    "updated_at",
                )
            )
            updated = PaymentStatusService().transition(
                attempt_reference=locked.public_reference,
                new_status=target_status,
                source="provider_response",
                source_event_reference=f"init-response:{locked.id}",
                reason_code="provider_initiation_response",
                occurred_at=occurred_at,
                safe_metadata=response.get("safe_metadata") or {},
            )
            if target_status in {"failed", "captured", "disputed"} and updated.status == target_status:
                PaymentStatusService().publish_canonical_event(
                    attempt=updated,
                    event_type=f"payment.{target_status}",
                    source_reference=f"init-response:{locked.id}",
                    provider_reference=provider_reference,
                    occurred_at=occurred_at,
                    verified_source="provider_response",
                )
            return updated or locked

    def _mark_ambiguous(self, attempt, code):
        with transaction.atomic():
            locked = PaymentAttempt.objects.select_for_update().get(pk=attempt.pk)
            locked.reconciliation_required = True
            locked.failure_code = code
            locked.safe_failure_message = "Payment is being confirmed. Do not pay again yet."
            locked.save(
                update_fields=(
                    "reconciliation_required",
                    "failure_code",
                    "safe_failure_message",
                    "updated_at",
                )
            )
            PaymentStatusService().transition(
                attempt_reference=locked.public_reference,
                new_status="pending",
                source="provider_response",
                source_event_reference=f"ambiguous:{locked.id}",
                reason_code=code,
            )
            locked.refresh_from_db()
            PaymentStatusService().publish_canonical_event(
                attempt=locked,
                event_type="payment.pending",
                source_reference=f"ambiguous:{locked.id}",
                occurred_at=timezone.now(),
                verified_source="server_provider_request",
                extra={"reason_code": code},
            )
            return locked

    def _mark_failed(self, attempt, code, safe_message):
        updated = PaymentStatusService().transition(
            attempt_reference=attempt.public_reference,
            new_status="failed",
            source="provider_response",
            source_event_reference=f"init-failure:{attempt.id}",
            reason_code=code,
        )
        if updated:
            updated.failure_code = code
            updated.safe_failure_message = safe_message
            updated.save(
                update_fields=("failure_code", "safe_failure_message", "updated_at")
            )
            PaymentStatusService().publish_canonical_event(
                attempt=updated,
                event_type="payment.failed",
                source_reference=f"init-failure:{attempt.id}",
                occurred_at=updated.failed_at or timezone.now(),
                verified_source="provider_response",
            )
        return updated

    @staticmethod
    def _safe_customer_action(action):
        if not isinstance(action, dict):
            return {}
        allowed = {"type", "url", "instructions", "expires_at"}
        safe = {key: value for key, value in action.items() if key in allowed}
        if "url" in safe:
            from urllib.parse import urlparse

            parsed = urlparse(str(safe["url"]))
            if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
                safe.pop("url")
        return safe_json(safe)
