from django.conf import settings

from apps.core.services.feature_flag_service import FeatureFlagService
from apps.core.services.settings_service import SettingsService


class ConfigurationAdapter:
    """Reads commerce policy through Module 01 with fail-closed defaults."""

    def checkout_enabled(self):
        return FeatureFlagService().evaluate_flag(
            "commerce.checkout.enabled",
            default=bool(getattr(settings, "COMMERCE_CHECKOUT_ENABLED", False)),
        )

    def supported_currencies(self):
        service = SettingsService()
        configured = service.get_setting("commerce.supported_currencies", default=None)
        if isinstance(configured, (list, tuple)) and configured:
            return tuple(str(value).upper() for value in configured)
        default_currency = service.get_setting("platform.default_currency", default=None)
        if isinstance(default_currency, str) and default_currency:
            return (default_currency.upper(),)
        return tuple(
            str(currency).upper()
            for currency in getattr(
                settings,
                "COMMERCE_SUPPORTED_CURRENCIES",
                getattr(settings, "RESOURCE_SUPPORTED_CURRENCIES", ("TZS",)),
            )
        )
