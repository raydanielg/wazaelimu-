from django.conf import settings
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.payments.adapters.registry import provider_adapter_registry
from apps.payments.integrations.secret_resolver import EnvironmentSecretResolver
from apps.payments.models import PaymentMethodDefinition, PaymentProvider, ProviderAccount


class ProviderRegistryService:
    def __init__(self, *, registry=None, secret_resolver=None):
        self.registry = registry or provider_adapter_registry
        self.secret_resolver = secret_resolver or EnvironmentSecretResolver()

    def get_adapter(self, provider):
        if provider.status != "enabled":
            raise DomainError(
                "Payment provider is not enabled.",
                code="PAYMENT_PROVIDER_UNAVAILABLE",
                status_code=503,
            )
        if provider.environment != getattr(settings, "PAYMENTS_ENVIRONMENT", "sandbox"):
            raise DomainError(
                "Payment provider is not enabled in this environment.",
                code="PAYMENT_PROVIDER_UNAVAILABLE",
                status_code=503,
            )
        adapter = self.registry.get(provider)
        return adapter

    def validate_account(self, account):
        if account.status != "active" or account.environment != account.provider.environment:
            raise DomainError(
                "Payment provider account is not active.",
                code="PAYMENT_CONFIGURATION_INVALID",
                status_code=503,
            )
        adapter = self.get_adapter(account.provider)
        if account.secret_reference:
            self.secret_resolver.resolve(account.secret_reference)
        adapter.validate_provider_configuration(
            account=account, secret_resolver=self.secret_resolver
        )
        account.last_verified_at = timezone.now()
        account.save(update_fields=("last_verified_at", "updated_at"))
        return {
            "provider_code": account.provider.code,
            "account_code": account.account_code,
            "environment": account.environment,
            "verified_at": timezone.now(),
        }

    def active_methods(self, *, currency=None):
        candidates = PaymentMethodDefinition.objects.filter(
            status="active",
            provider_account__status="active",
            provider_account__provider__status="enabled",
        ).select_related("provider_account", "provider_account__provider")
        result = []
        for method in candidates:
            if method.provider_account.environment != method.provider_account.provider.environment:
                continue
            if method.provider_account.last_verified_at is None:
                continue
            try:
                adapter = self.get_adapter(method.provider_account.provider)
            except DomainError:
                continue
            caps = adapter.capabilities
            if not caps.payment_initiation_supported:
                continue
            if not caps.supported_currencies or not caps.supported_payment_methods:
                continue
            if method.method_code not in caps.supported_payment_methods:
                continue
            currencies = {str(code).upper() for code in method.currency_codes}
            if currency:
                code = currency.upper()
                if code not in currencies or code not in caps.supported_currencies:
                    continue
            elif not currencies.intersection(caps.supported_currencies):
                continue
            result.append(method)
        return result

    @staticmethod
    def get_active_account(provider_code, account_code):
        account = (
            ProviderAccount.objects.select_related("provider")
            .filter(
                provider__code=provider_code,
                account_code=account_code,
                provider__status="enabled",
                status="active",
                last_verified_at__isnull=False,
            )
            .first()
        )
        if account is None:
            raise DomainError(
                "Payment provider account is unavailable.",
                code="PAYMENT_PROVIDER_UNAVAILABLE",
                status_code=404,
            )
        if account.environment != account.provider.environment:
            raise DomainError(
                "Payment provider account environment is invalid.",
                code="PAYMENT_CONFIGURATION_INVALID",
                status_code=503,
            )
        return account

    @staticmethod
    def get_enabled_provider(provider_code):
        provider = PaymentProvider.objects.filter(
            code=provider_code, status="enabled"
        ).first()
        if provider is None:
            raise DomainError(
                "Payment provider is unavailable.",
                code="PAYMENT_PROVIDER_UNAVAILABLE",
                status_code=404,
            )
        return provider
