from django.core.management.base import BaseCommand, CommandError

from apps.payments.models import PaymentProvider, ProviderAccount
from apps.payments.services.provider_registry_service import ProviderRegistryService


class Command(BaseCommand):
    help = "Validate enabled provider configuration without printing secret values."

    def handle(self, *args, **options):
        service = ProviderRegistryService()
        accounts = ProviderAccount.objects.filter(status="active").select_related("provider")
        failures = []
        for account in accounts:
            try:
                service.validate_account(account)
            except Exception as exc:
                failures.append(f"{account.provider.code}/{account.account_code}: {getattr(exc, 'code', 'configuration_error')}")
        if not PaymentProvider.objects.filter(status="enabled").exists():
            self.stdout.write(
                self.style.WARNING("No enabled providers. This is expected before provider onboarding.")
            )
        if failures:
            for failure in failures:
                self.stderr.write(self.style.ERROR(failure))
            raise CommandError("Provider configuration verification failed.")
        self.stdout.write(self.style.SUCCESS("Provider configuration references verified."))
