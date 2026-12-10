from apps.common.exceptions import DomainError


class FinanceApprovalAdapter:
    """Finance-owned refund approval integration; no Finance service is installed."""

    def verify_refund_approval(self, *, refund, approval_reference, approver_reference):
        raise DomainError(
            "Finance refund approval is unavailable.",
            code="PAYMENT_REFUND_NOT_ALLOWED",
            status_code=503,
        )
