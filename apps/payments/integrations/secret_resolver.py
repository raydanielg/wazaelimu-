import os

from apps.payments.exceptions import PaymentProviderError


class EnvironmentSecretResolver:
    """Resolves explicit environment-variable references without persisting secret values."""

    def resolve(self, reference):
        if not reference:
            raise PaymentProviderError(
                "Provider secret reference is not configured.",
                code="PAYMENT_CONFIGURATION_INVALID",
                retryable=False,
            )
        value = os.environ.get(reference)
        if not value:
            raise PaymentProviderError(
                "Provider secret is unavailable.",
                code="PAYMENT_CONFIGURATION_INVALID",
                retryable=False,
            )
        return value
