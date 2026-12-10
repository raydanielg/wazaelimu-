from apps.common.exceptions import DomainError
from apps.core.models import PlatformSetting
from apps.core.services.feature_flag_service import FeatureFlagService
from apps.core.services.settings_service import SettingsService

ALLOWED_ACCESS_TYPES = {"read", "stream", "download", "embed"}
REFUND_POLICIES = {"manual_review", "revoke", "retain", "partial_revoke"}


class EntitlementConfiguration:
    def __init__(self, *, settings_service=None, feature_flags=None):
        self.settings = settings_service or SettingsService()
        self.feature_flags = feature_flags or FeatureFlagService()

    def enabled_for(self, user_id=None):
        return self.feature_flags.evaluate_flag(
            "entitlements.enabled",
            context={"user_id": str(user_id)} if user_id else {},
            default=False,
        )

    def read(self, key, default):
        setting = PlatformSetting.objects.filter(key=key, is_active=True).first()
        if setting is None:
            return default, "default"
        return self.settings.get_setting(key, default), str(setting.version)

    def purchase_access_types(self):
        value, version = self.read("entitlements.purchase_access_types", ["read"])
        if (
            not isinstance(value, list)
            or not value
            or any(not isinstance(item, str) or item not in ALLOWED_ACCESS_TYPES for item in value)
        ):
            raise DomainError(
                "Entitlement access policy is invalid.",
                code="ENTITLEMENT_POLICY_INVALID",
                status_code=503,
            )
        return list(dict.fromkeys(value)), version

    def validity_days(self):
        value, _ = self.read("entitlements.default_validity_days", None)
        if value is None:
            return None
        try:
            days = int(value)
        except (TypeError, ValueError) as exc:
            raise DomainError(
                "Entitlement validity policy is invalid.",
                code="ENTITLEMENT_POLICY_INVALID",
                status_code=503,
            ) from exc
        if days < 1:
            raise DomainError(
                "Entitlement validity policy is invalid.",
                code="ENTITLEMENT_POLICY_INVALID",
                status_code=503,
            )
        return days

    def refund_access_policy(self):
        value, version = self.read("entitlements.refund_access_policy", "manual_review")
        if value not in REFUND_POLICIES:
            raise DomainError(
                "Refund access policy is invalid.",
                code="ENTITLEMENT_POLICY_INVALID",
                status_code=503,
            )
        return value, version
