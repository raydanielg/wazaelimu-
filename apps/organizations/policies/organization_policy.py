import logging

from apps.core.services.policy_service import PolicyService

logger = logging.getLogger(__name__)


class OrganizationPolicy:
    DEFAULTS = {
        "require_legal_entity_for_activation": False,
        "allow_draft_without_legal_entity": True,
        "invitation_expiry_hours": 72,
        "minimum_active_owners": 1,
        "require_verified_identity": True,
    }

    def configuration(self):
        try:
            result = PolicyService().evaluate_policy("organizations.onboarding")
            if result.get("active"):
                return {**self.DEFAULTS, **result.get("configuration", {})}
        except Exception:
            logger.warning("Module 06 policy lookup failed; using secure defaults", exc_info=True)
        return dict(self.DEFAULTS)
