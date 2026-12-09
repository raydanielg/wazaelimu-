from apps.core.services.policy_service import PolicyService
from apps.creators.exceptions import CreatorPermissionDenied, CreatorValidationError


class EligibilityService:
    def policy(self, key):
        try:
            result = PolicyService().evaluate_policy(key)
            return result.get("configuration", {}) if result.get("active") else {}
        except Exception:
            return {}

    def validate_user(self, user, key, creator_type=None):
        config = self.policy(key)
        if not config.get("enabled", False):
            raise CreatorPermissionDenied("This onboarding workflow is disabled by platform policy.")
        if not user or not user.is_authenticated:
            raise CreatorPermissionDenied("Authentication is required.")
        if config.get("require_active_account", True) and (not user.is_active or user.account_status != "active"):
            raise CreatorValidationError("An active verified account is required.")
        if config.get("require_verified_contact", True) and not (user.email_verified_at or user.phone_verified_at or user.is_verified):
            raise CreatorValidationError("A verified email or phone number is required before applying.")
        if creator_type:
            allowed = config.get("allowed_creator_types")
            if allowed and creator_type not in allowed:
                raise CreatorValidationError("The selected creator type is not permitted by policy.")
        return config
