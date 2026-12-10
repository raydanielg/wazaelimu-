from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count

from apps.payments.adapters.registry import provider_adapter_registry
from apps.payments.models import (
    PaymentAttempt,
    PaymentMethodDefinition,
    PaymentProvider,
    ProviderAccount,
    WebhookEvent,
)


class Command(BaseCommand):
    help = "Verify payment model and provider configuration consistency."

    def handle(self, *args, **options):
        errors = []
        for provider in PaymentProvider.objects.filter(status="enabled"):
            if provider.adapter_code not in provider_adapter_registry.registered_codes():
                errors.append(f"{provider.code}: adapter is not registered")
        for account in ProviderAccount.objects.filter(status="active").select_related("provider"):
            if account.environment != account.provider.environment:
                errors.append(f"{account.account_code}: environment mismatch")
            if account.provider.status != "enabled":
                errors.append(f"{account.account_code}: provider is not enabled")
        for method in PaymentMethodDefinition.objects.filter(status="active").select_related(
            "provider_account__provider"
        ):
            if not method.currency_codes:
                errors.append(f"{method.method_code}: no currencies configured")
        duplicate_idempotency = (
            PaymentAttempt.objects.values("provider_account_id", "idempotency_key")
            .annotate(total=Count("id"))
            .filter(total__gt=1)
            .count()
        )
        if duplicate_idempotency:
            errors.append("duplicate payment attempt idempotency keys detected")

        self.stdout.write(f"Providers: {PaymentProvider.objects.count()}")
        self.stdout.write(f"Attempts: {PaymentAttempt.objects.count()}")
        self.stdout.write(f"Webhook events: {WebhookEvent.objects.count()}")
        if not PaymentProvider.objects.filter(status="enabled").exists():
            self.stdout.write(
                self.style.WARNING("No provider is enabled; payment collection is unavailable.")
            )
        if errors:
            for error in errors:
                self.stderr.write(self.style.ERROR(error))
            raise CommandError("Payment verification found configuration or integrity errors.")
        self.stdout.write(self.style.SUCCESS("Payment integrity checks passed."))
