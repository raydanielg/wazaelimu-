from datetime import UTC, datetime

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.core.middleware.request_context_middleware import get_correlation_id
from apps.payments.adapters.base import WebhookVerification
from apps.payments.integrations.audit_adapter import PaymentAuditAdapter
from apps.payments.models import WebhookEvent
from apps.payments.services.provider_registry_service import ProviderRegistryService
from apps.payments.services.security import payload_hash, safe_json

_SAFE_EVENT_KEYS = {
    "event_type",
    "payment_reference",
    "provider_transaction_reference",
    "provider_refund_reference",
    "provider_order_reference",
    "merchant_reference",
    "amount",
    "currency",
    "occurred_at",
    "reason_code",
    "refund_reference",
    "dispute_reference",
    "provider_dispute_reference",
    "dispute_type",
    "dispute_status",
    "disputed_amount",
    "evidence_deadline",
    "outcome",
    "metadata",
}


class WebhookIngestionService:
    def __init__(self, *, provider_service=None):
        self.providers = provider_service or ProviderRegistryService()

    def receive(self, *, provider_code, account_code, raw_body, headers, correlation_id=""):
        max_bytes = int(getattr(settings, "PAYMENTS_WEBHOOK_MAX_BYTES", 1_048_576))
        digest = payload_hash(raw_body)
        if len(raw_body) > max_bytes:
            raise DomainError(
                "Webhook payload exceeds the configured size limit.",
                code="PAYMENT_CALLBACK_INVALID",
                status_code=413,
            )
        account = self.providers.get_active_account(provider_code, account_code)
        adapter = self.providers.get_adapter(account.provider)
        if not adapter.capabilities.webhook_supported:
            raise DomainError(
                "Provider webhook verification is not configured.",
                code="PAYMENT_PROVIDER_UNAVAILABLE",
                status_code=503,
            )

        try:
            verification = adapter.verify_webhook(
                raw_body=raw_body,
                headers=headers,
                account=account,
                secret_resolver=self.providers.secret_resolver,
            )
        except Exception as exc:
            self._record_rejection(
                account=account, digest=digest, reason="verification_error", correlation_id=correlation_id
            )
            raise DomainError(
                "Payment callback could not be verified.",
                code="PAYMENT_CALLBACK_INVALID",
                status_code=401,
            ) from exc

        if not isinstance(verification, WebhookVerification):
            self._record_rejection(
                account=account, digest=digest, reason="invalid_verification_contract", correlation_id=correlation_id
            )
            raise DomainError(
                "Payment callback could not be verified.",
                code="PAYMENT_CALLBACK_INVALID",
                status_code=401,
            )
        timestamp_valid = self._timestamp_is_acceptable(verification.occurred_at)
        checks_pass = (
            verification.signature_valid
            and verification.timestamp_valid
            and timestamp_valid
            and verification.merchant_reference == account.merchant_reference
            and bool(verification.provider_event_id)
            and verification.replay_check_passed
        )
        if not checks_pass:
            self._record_rejection(
                account=account, digest=digest, reason="verification_rejected", correlation_id=correlation_id
            )
            raise DomainError(
                "Payment callback could not be verified.",
                code="PAYMENT_CALLBACK_INVALID",
                status_code=401,
            )

        try:
            normalized = adapter.normalize_webhook_event(
                raw_body=raw_body,
                headers=headers,
                account=account,
                verification=verification,
            )
        except Exception as exc:
            self._record_rejection(
                account=account, digest=digest, reason="normalization_error", correlation_id=correlation_id
            )
            raise DomainError(
                "Payment callback payload is invalid.",
                code="PAYMENT_CALLBACK_INVALID",
                status_code=400,
            ) from exc
        if not isinstance(normalized, dict):
            raise DomainError(
                "Payment callback payload is invalid.",
                code="PAYMENT_CALLBACK_INVALID",
                status_code=400,
            )
        if (
            str(normalized.get("provider_event_id") or "") != verification.provider_event_id
            or not normalized.get("event_type")
            or not normalized.get("payment_reference")
            or str(normalized.get("merchant_reference") or "")
            != verification.merchant_reference
        ):
            self._record_rejection(
                account=account, digest=digest, reason="event_identity_mismatch", correlation_id=correlation_id
            )
            raise DomainError(
                "Payment callback payload is invalid.",
                code="PAYMENT_CALLBACK_INVALID",
                status_code=400,
            )
        safe_payload = {
            key: safe_json(value)
            for key, value in normalized.items()
            if key in _SAFE_EVENT_KEYS
        }
        safe_payload["provider_event_id"] = verification.provider_event_id
        occurred_at = verification.occurred_at
        if occurred_at and timezone.is_naive(occurred_at):
            occurred_at = occurred_at.replace(tzinfo=UTC)
        safe_payload["occurred_at"] = occurred_at.isoformat() if occurred_at else None
        dedupe_key = f"provider-event:{verification.provider_event_id}"
        event_id_collision = False
        with transaction.atomic():
            event, created = WebhookEvent.objects.get_or_create(
                provider_account=account,
                idempotency_key=dedupe_key,
                defaults={
                    "provider_event_id": verification.provider_event_id[:180],
                    "event_type": str(normalized["event_type"])[:100],
                    "provider_event_timestamp": occurred_at,
                    "signature_verified": True,
                    "merchant_verified": True,
                    "timestamp_verified": True,
                    "replay_check_status": "passed",
                    "processing_status": "queued",
                    "safe_payload": safe_payload,
                    "payload_hash": digest,
                    "correlation_id": correlation_id or get_correlation_id() or "",
                    "received_at": timezone.now(),
                },
            )
            if not created and event.payload_hash != digest:
                WebhookEvent.objects.get_or_create(
                    provider_account=account,
                    idempotency_key=f"event-id-collision:{verification.provider_event_id}:{digest}",
                    defaults={
                        "event_type": "event_id_collision",
                        "signature_verified": True,
                        "merchant_verified": True,
                        "timestamp_verified": True,
                        "replay_check_status": "collision",
                        "processing_status": "rejected",
                        "safe_payload": {},
                        "payload_hash": digest,
                        "correlation_id": correlation_id or get_correlation_id() or "",
                        "received_at": timezone.now(),
                        "failure_code": "provider_event_id_payload_collision",
                    },
                )
                event_id_collision = True
            elif created:
                PaymentAuditAdapter().record(
                    action="payments.webhook.received_verified",
                    object_type="payment_webhook",
                    object_id=event.pk,
                    metadata={
                        "provider_code": account.provider.code,
                        "event_type": event.event_type,
                        "provider_event_id": event.provider_event_id,
                        "payload_hash": digest,
                    },
                    correlation_id=correlation_id,
                )
        if event_id_collision:
            raise DomainError(
                "Payment callback event was already received with different content.",
                code="PAYMENT_CALLBACK_REPLAYED",
                status_code=409,
            )
        return event, created

    @staticmethod
    def _timestamp_is_acceptable(occurred_at):
        # Provider-specific freshness rules belong to the adapter that knows the contract.
        return isinstance(occurred_at, datetime) and not timezone.is_naive(occurred_at)

    @staticmethod
    def _record_rejection(*, account, digest, reason, correlation_id):
        key = f"rejected:{digest}"
        try:
            WebhookEvent.objects.get_or_create(
                provider_account=account,
                idempotency_key=key,
                defaults={
                    "event_type": "unverified",
                    "signature_verified": False,
                    "merchant_verified": False,
                    "timestamp_verified": False,
                    "replay_check_status": "rejected",
                    "processing_status": "rejected",
                    "safe_payload": {},
                    "payload_hash": digest,
                    "correlation_id": correlation_id or get_correlation_id() or "",
                    "received_at": timezone.now(),
                    "failure_code": reason,
                },
            )
            PaymentAuditAdapter().record(
                action="payments.webhook.rejected",
                object_type="payment_webhook",
                object_id=digest[:36],
                metadata={"failure_code": reason, "payload_hash": digest},
                correlation_id=correlation_id,
            )
        except IntegrityError:
            # A concurrent duplicate rejection has already been durably recorded.
            return
