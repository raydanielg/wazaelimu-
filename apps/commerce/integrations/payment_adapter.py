from apps.common.exceptions import DomainError


class PaymentAdapter:
    """Payments contract seam; this repository has no Payments module installed."""

    def initiate(self, *, order, idempotency_key, correlation_id=""):
        raise DomainError(
            "Payment initiation is temporarily unavailable.",
            code="PAYMENTS_UNAVAILABLE",
            status_code=503,
            details={"order_reference": order.order_reference, "retryable": True},
        )

    def get_safe_status(self, payment_attempt_reference):
        raise DomainError(
            "Payment status is temporarily unavailable.",
            code="PAYMENTS_UNAVAILABLE",
            status_code=503,
            details={"retryable": True},
        )
