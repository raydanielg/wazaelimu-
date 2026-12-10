from dataclasses import dataclass, field
from datetime import datetime

from apps.payments.exceptions import UnsupportedProviderOperation


@dataclass(frozen=True)
class AdapterCapabilities:
    payment_initiation_supported: bool = False
    webhook_supported: bool = False
    status_inquiry_supported: bool = False
    full_refund_supported: bool = False
    partial_refund_supported: bool = False
    refund_status_inquiry_supported: bool = False
    payout_supported: bool = False
    payout_status_inquiry_supported: bool = False
    settlement_report_supported: bool = False
    mobile_money_supported: bool = False
    card_supported: bool = False
    bank_transfer_supported: bool = False
    supported_currencies: tuple[str, ...] = ()
    supported_payment_methods: tuple[str, ...] = ()


@dataclass(frozen=True)
class WebhookVerification:
    signature_valid: bool
    timestamp_valid: bool
    merchant_reference: str
    provider_event_id: str
    occurred_at: datetime | None
    replay_check_passed: bool
    safe_event: dict = field(default_factory=dict)


class BaseProviderAdapter:
    """Provider contract. Concrete cryptographic rules must come from provider documentation."""

    adapter_code = ""
    capabilities = AdapterCapabilities()

    def validate_provider_configuration(self, *, account, secret_resolver):
        raise UnsupportedProviderOperation("Provider adapter configuration is not implemented.")

    def health_check(self, *, account, secret_resolver):
        raise UnsupportedProviderOperation("Provider health checks are not implemented.")

    def create_payment(self, *, attempt, account, secret_resolver):
        raise UnsupportedProviderOperation("Payment initiation is not implemented.")

    def verify_webhook(self, *, raw_body, headers, account, secret_resolver):
        raise UnsupportedProviderOperation("Webhook verification is not implemented.")

    def normalize_webhook_event(self, *, raw_body, headers, account, verification):
        raise UnsupportedProviderOperation("Webhook normalization is not implemented.")

    def query_payment_status(self, *, attempt, account, secret_resolver):
        raise UnsupportedProviderOperation("Payment status inquiry is not implemented.")

    def refund_payment(self, *, refund, account, secret_resolver):
        raise UnsupportedProviderOperation("Refund execution is not implemented.")

    def query_refund_status(self, *, refund_attempt, account, secret_resolver):
        raise UnsupportedProviderOperation("Refund status inquiry is not implemented.")

    def create_payout(self, *, instruction, account, secret_resolver):
        raise UnsupportedProviderOperation("Payout execution is not implemented.")

    def query_payout_status(self, *, payout, account, secret_resolver):
        raise UnsupportedProviderOperation("Payout status inquiry is not implemented.")

    def fetch_settlement_report(self, *, account, period_start, period_end, secret_resolver):
        raise UnsupportedProviderOperation("Settlement reports are not implemented.")
