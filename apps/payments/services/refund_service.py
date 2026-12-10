import uuid
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.common.exceptions import DomainConflictError, DomainError
from apps.payments.exceptions import PaymentProviderError
from apps.payments.integrations.finance_approval_adapter import FinanceApprovalAdapter
from apps.payments.models import (
    PaymentAttempt,
    PaymentReconciliationException,
    Refund,
    RefundAttempt,
    RefundStatusHistory,
)
from apps.payments.services.payment_event_service import PaymentEventService
from apps.payments.services.provider_registry_service import ProviderRegistryService
from apps.payments.services.security import safe_json


class RefundService:
    def __init__(self, *, provider_service=None, approval_adapter=None, secret_resolver=None):
        self.providers = provider_service or ProviderRegistryService()
        self.approvals = approval_adapter or FinanceApprovalAdapter()
        self.secret_resolver = secret_resolver

    @transaction.atomic
    def request_refund(
        self,
        *,
        attempt_reference,
        requested_amount,
        currency,
        refund_type,
        reason_code,
        requester_reference,
        idempotency_key,
    ):
        try:
            amount = Decimal(str(requested_amount))
            requester = uuid.UUID(str(requester_reference))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DomainError("Refund request is invalid.", code="PAYMENT_REFUND_NOT_ALLOWED") from exc
        if not amount.is_finite() or amount <= 0:
            raise DomainError("Refund amount must be positive.", code="PAYMENT_REFUND_LIMIT_EXCEEDED")
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 128:
            raise DomainError("A valid idempotency key is required.", code="PAYMENT_IDEMPOTENCY_REQUIRED")
        attempt = PaymentAttempt.objects.select_for_update().filter(
            public_reference=attempt_reference
        ).first()
        if attempt is None or attempt.status != "captured":
            raise DomainError(
                "Refund requires a captured payment.",
                code="PAYMENT_REFUND_NOT_ALLOWED",
                status_code=409,
            )
        if str(currency or "").upper() != attempt.currency:
            raise DomainError(
                "Refund currency must match the captured payment.",
                code="PAYMENT_CURRENCY_UNSUPPORTED",
            )
        if refund_type not in {"full", "partial"}:
            raise DomainError("Refund type is invalid.", code="PAYMENT_REFUND_NOT_ALLOWED")
        existing = Refund.objects.filter(
            payment_attempt=attempt, idempotency_key=key
        ).first()
        if existing:
            if (
                existing.requested_amount != amount
                or existing.refund_type != refund_type
                or existing.currency != str(currency or "").upper()
                or existing.requester_reference != requester
            ):
                raise DomainConflictError("Refund idempotency key was reused with different terms.")
            return existing
        committed = (
            Refund.objects.filter(
                payment_attempt=attempt,
                status__in=("pending_approval", "approved", "submitting", "processing", "completed"),
            ).aggregate(total=Sum("requested_amount"))["total"]
            or Decimal("0")
        )
        if committed + amount > attempt.amount:
            raise DomainError(
                "Refund amount exceeds the remaining captured amount.",
                code="PAYMENT_REFUND_LIMIT_EXCEEDED",
            )
        if refund_type == "full" and committed + amount != attempt.amount:
            raise DomainError(
                "Full refund must consume the remaining captured amount.",
                code="PAYMENT_REFUND_LIMIT_EXCEEDED",
            )
        refund = Refund.objects.create(
            refund_reference="RFD" + uuid.uuid4().hex[:24].upper(),
            payment_attempt=attempt,
            order_reference=attempt.order_reference,
            requested_amount=amount,
            currency=attempt.currency,
            refund_type=refund_type,
            status="pending_approval",
            reason_code=str(reason_code or "unspecified")[:80],
            requester_reference=requester,
            requested_at=timezone.now(),
            idempotency_key=key,
        )
        RefundStatusHistory.objects.create(
            refund=refund,
            previous_status="",
            new_status="pending_approval",
            source="internal_service",
            reason_code="refund_requested",
            occurred_at=refund.requested_at,
        )
        return refund

    @transaction.atomic
    def approve(self, *, refund_reference, approver_reference, approval_reference):
        refund = Refund.objects.select_for_update().filter(
            refund_reference=refund_reference
        ).select_related("payment_attempt").first()
        if refund is None:
            raise DomainError("Refund was not found.", code="NOT_FOUND", status_code=404)
        approver = uuid.UUID(str(approver_reference))
        if approver == refund.requester_reference:
            raise DomainError(
                "The requester cannot approve the same refund.",
                code="PAYMENT_REFUND_NOT_ALLOWED",
                status_code=403,
            )
        self.approvals.verify_refund_approval(
            refund=refund,
            approval_reference=approval_reference,
            approver_reference=approver,
        )
        if refund.status != "pending_approval":
            raise DomainConflictError("Refund is not awaiting approval.")
        previous = refund.status
        refund.status = "approved"
        refund.approved_amount = refund.requested_amount
        refund.approver_reference = approver
        refund.approval_reference = str(approval_reference)[:160]
        refund.approved_at = timezone.now()
        refund.save()
        RefundStatusHistory.objects.create(
            refund=refund,
            previous_status=previous,
            new_status="approved",
            source="finance_approval",
            source_event_reference=refund.approval_reference,
            occurred_at=refund.approved_at,
        )
        return refund

    def execute(self, *, refund_reference):
        refund = self._prepare_execution(refund_reference)
        attempt = refund.payment_attempt
        account = attempt.provider_account
        adapter = self.providers.get_adapter(account.provider)
        partial = refund.refund_type == "partial"
        if not adapter.capabilities.full_refund_supported or (
            partial and not adapter.capabilities.partial_refund_supported
        ):
            raise DomainError(
                "Provider refund capability is not configured.",
                code="PAYMENT_OPERATION_UNSUPPORTED",
                status_code=503,
            )
        try:
            response = adapter.refund_payment(
                refund=refund,
                account=account,
                secret_resolver=self.secret_resolver or self.providers.secret_resolver,
            )
        except PaymentProviderError:
            # An ambiguous provider response must be queried; never submit blindly again.
            self._mark_processing(refund, "provider_response_ambiguous")
            return Refund.objects.get(pk=refund.pk)
        return self._record_submission(refund, response)

    @transaction.atomic
    def _prepare_execution(self, refund_reference):
        attempt_id = Refund.objects.filter(
            refund_reference=refund_reference
        ).values_list("payment_attempt_id", flat=True).first()
        if attempt_id is None:
            raise DomainError("Refund was not found.", code="NOT_FOUND", status_code=404)
        PaymentAttempt.objects.select_for_update().get(pk=attempt_id)
        refund = Refund.objects.select_for_update().filter(
            refund_reference=refund_reference
        ).select_related("payment_attempt", "payment_attempt__provider_account").first()
        if refund is None:
            raise DomainError("Refund was not found.", code="NOT_FOUND", status_code=404)
        if refund.status != "approved" or not refund.approval_reference:
            raise DomainError(
                "Refund has no verified Finance approval.",
                code="PAYMENT_REFUND_NOT_ALLOWED",
                status_code=403,
            )
        if refund.payment_attempt.status != "captured":
            raise DomainConflictError("Only captured payments can be refunded.")
        attempt = refund.payment_attempt
        completed = (
            Refund.objects.filter(payment_attempt=attempt, status="completed")
            .exclude(pk=refund.pk)
            .aggregate(total=Sum("completed_amount"))["total"]
            or Decimal("0")
        )
        open_amount = (
            Refund.objects.filter(
                payment_attempt=attempt,
                status__in=("approved", "submitting", "processing"),
            )
            .exclude(pk=refund.pk)
            .aggregate(total=Sum("approved_amount"))["total"]
            or Decimal("0")
        )
        if completed + open_amount + refund.approved_amount > attempt.amount:
            raise DomainError(
                "Refund amount exceeds the remaining captured amount.",
                code="PAYMENT_REFUND_LIMIT_EXCEEDED",
            )
        sequence = (refund.attempts.order_by("-attempt_sequence").values_list(
            "attempt_sequence", flat=True
        ).first() or 0) + 1
        RefundAttempt.objects.get_or_create(
            refund=refund,
            attempt_sequence=sequence,
            defaults={
                "idempotency_key": f"refund:{refund.refund_reference}:{sequence}",
                "request_timestamp": timezone.now(),
                "correlation_id": attempt.correlation_id,
            },
        )
        previous = refund.status
        refund.status = "submitting"
        refund.submitted_at = timezone.now()
        refund.save(update_fields=("status", "submitted_at", "updated_at"))
        RefundStatusHistory.objects.create(
            refund=refund,
            previous_status=previous,
            new_status="submitting",
            source="payment_service",
            reason_code="provider_submission_started",
            occurred_at=refund.submitted_at,
        )
        return refund

    @transaction.atomic
    def _record_submission(self, refund, response):
        locked = Refund.objects.select_for_update().get(pk=refund.pk)
        refund_attempt = locked.attempts.order_by("-attempt_sequence").first()
        if not isinstance(response, dict):
            locked.status = "processing"
            locked.save(update_fields=("status", "updated_at"))
            return locked
        provider_reference = str(response.get("provider_refund_reference") or "")[:180]
        refund_attempt.provider_refund_reference = provider_reference
        refund_attempt.provider_status = str(response.get("status") or "pending")[:100]
        refund_attempt.attempt_status = "processing"
        refund_attempt.response_timestamp = timezone.now()
        refund_attempt.save()
        locked.provider_refund_reference = provider_reference
        locked.status = "processing"
        locked.save(update_fields=("provider_refund_reference", "status", "updated_at"))
        RefundStatusHistory.objects.create(
            refund=locked,
            previous_status="submitting",
            new_status="processing",
            source="provider_response",
            source_event_reference=provider_reference,
            occurred_at=timezone.now(),
            safe_metadata=safe_json(response.get("safe_metadata") or {}),
        )
        return locked

    @staticmethod
    def _mark_processing(refund, reason):
        Refund.objects.filter(pk=refund.pk, status="submitting").update(status="processing")
        RefundStatusHistory.objects.create(
            refund=refund,
            previous_status="submitting",
            new_status="processing",
            source="provider_response",
            reason_code=reason,
            occurred_at=timezone.now(),
        )

    @transaction.atomic
    def process_provider_event(self, *, payment_attempt, webhook_event, normalized_event):
        refund_reference = str(normalized_event.get("refund_reference") or "")
        refund = Refund.objects.select_for_update().filter(
            refund_reference=refund_reference,
            payment_attempt=payment_attempt,
        ).first()
        if refund is None or refund.status not in {"submitting", "processing"}:
            payment_attempt.reconciliation_required = True
            payment_attempt.save(update_fields=("reconciliation_required", "updated_at"))
            PaymentReconciliationException.objects.create(
                payment_attempt=payment_attempt,
                provider_transaction_reference=normalized_event.get(
                    "provider_refund_reference", ""
                )[:180],
                exception_type="refund_mismatch",
                amount=Decimal(str(normalized_event.get("amount") or 0)),
                currency=str(normalized_event.get("currency") or "").upper(),
            )
            return None
        try:
            amount = Decimal(str(normalized_event.get("amount")))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DomainError(
                "Refund event amount is invalid.", code="PAYMENT_CALLBACK_INVALID"
            ) from exc
        currency = str(normalized_event.get("currency") or "").upper()
        merchant = str(normalized_event.get("merchant_reference") or "")
        if (
            not amount.is_finite()
            or amount <= 0
            or amount != (refund.approved_amount or refund.requested_amount)
            or currency != refund.currency
            or merchant != payment_attempt.provider_account.merchant_reference
        ):
            payment_attempt.reconciliation_required = True
            payment_attempt.save(update_fields=("reconciliation_required", "updated_at"))
            PaymentReconciliationException.objects.create(
                payment_attempt=payment_attempt,
                provider_transaction_reference=str(
                    normalized_event.get("provider_refund_reference") or ""
                )[:180],
                exception_type="refund_mismatch",
                amount=amount if amount.is_finite() else None,
                currency=currency,
            )
            return None
        all_completed = (
            Refund.objects.filter(payment_attempt=payment_attempt, status="completed")
            .exclude(pk=refund.pk)
            .aggregate(total=Sum("completed_amount"))["total"]
            or Decimal("0")
        )
        if all_completed + amount > payment_attempt.amount:
            payment_attempt.reconciliation_required = True
            payment_attempt.save(update_fields=("reconciliation_required", "updated_at"))
            PaymentReconciliationException.objects.create(
                payment_attempt=payment_attempt,
                exception_type="refund_mismatch",
                amount=amount,
                currency=currency,
            )
            return None
        previous = refund.status
        refund.status = (
            "completed"
            if normalized_event.get("event_type") == "refund.completed"
            else "failed"
        )
        refund.completed_amount = amount if refund.status == "completed" else Decimal("0")
        refund.completed_at = timezone.now() if refund.status == "completed" else None
        refund.failed_at = timezone.now() if refund.status == "failed" else None
        provider_ref = str(normalized_event.get("provider_refund_reference") or "")[:180]
        refund.provider_refund_reference = provider_ref
        refund.save(
            update_fields=(
                "status",
                "completed_amount",
                "completed_at",
                "failed_at",
                "provider_refund_reference",
                "updated_at",
            )
        )
        RefundStatusHistory.objects.create(
            refund=refund,
            previous_status=previous,
            new_status=refund.status,
            source="provider_webhook",
            source_event_reference=webhook_event.provider_event_id,
            reason_code=str(normalized_event.get("reason_code") or "")[:100],
            occurred_at=webhook_event.provider_event_timestamp or timezone.now(),
            safe_metadata=safe_json(normalized_event.get("metadata") or {}),
        )
        if refund.status == "completed":
            event_id = uuid.uuid5(
                uuid.NAMESPACE_URL, f"refund:{refund.pk}:{webhook_event.provider_event_id}"
            )
            event_payload = {
                "event_id": str(event_id),
                "event_type": "payment.refund_completed",
                "payment_attempt_reference": payment_attempt.public_reference,
                "provider_transaction_reference": payment_attempt.provider_transaction_reference,
                "order_reference": payment_attempt.order_reference,
                "customer_reference": str(payment_attempt.customer_reference),
                "amount": str(amount),
                "currency": currency,
                "occurred_at": (
                    webhook_event.provider_event_timestamp or timezone.now()
                ).isoformat(),
                "verified_source": "provider_webhook",
                "correlation_id": payment_attempt.correlation_id,
            }
            outbox = PaymentEventService().publish(
                event_type="refund.completed",
                idempotency_key=f"refund-completed:{refund.pk}:{webhook_event.provider_event_id}",
                aggregate_reference=refund.refund_reference,
                payload=event_payload,
                correlation_id=payment_attempt.correlation_id,
            )
            from apps.payments.tasks import dispatch_commerce_payment_event_task

            transaction.on_commit(
                lambda: dispatch_commerce_payment_event_task.delay(str(outbox.pk))
            )
        return refund
