class FinanceAdapter:
    """Finance pricing interface. No Finance app or commission rules exist yet."""

    def get_commission_policy_snapshot(self, *, resource_snapshot, currency):
        return {
            "status": "unresolved",
            "policy_reference": None,
            "policy_snapshot": {},
        }
