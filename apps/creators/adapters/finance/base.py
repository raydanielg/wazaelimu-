class CreatorFinanceAdapter:
    """Future Module 24 boundary. Only authorized finance services may set payout references."""

    def validate_payout_profile_reference(self, user, reference):
        raise NotImplementedError("Finance payout integration is not implemented in Module 05.")

    def payout_readiness(self, creator_profile):
        return {"ready": False, "reason": "finance_module_unavailable"}
