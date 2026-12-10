from apps.common.exceptions import DomainError


class PaymentProviderError(DomainError):
    def __init__(self, message, *, code="PAYMENT_PROVIDER_UNAVAILABLE", retryable=True):
        super().__init__(
            message,
            code=code,
            status_code=503 if retryable else 400,
            details={"retryable": retryable},
        )


class PaymentProviderTimeout(PaymentProviderError):
    def __init__(self, message="Provider response is ambiguous."):
        super().__init__(message, code="PAYMENT_PROVIDER_TIMEOUT", retryable=True)


class UnsupportedProviderOperation(PaymentProviderError):
    def __init__(self, message="Provider does not support this operation."):
        super().__init__(message, code="PAYMENT_OPERATION_UNSUPPORTED", retryable=False)
