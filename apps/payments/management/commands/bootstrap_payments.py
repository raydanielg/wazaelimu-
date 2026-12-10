from django.core.management.base import BaseCommand

from apps.core.services.module_registry_service import ModuleRegistryService


class Command(BaseCommand):
    help = "Register Payments without enabling an unapproved provider."

    def handle(self, *args, **options):
        module = ModuleRegistryService().register_module(
            {
                "code": "payments",
                "name": "Payments & Provider Integration",
                "description": "Provider-neutral payment attempts, webhooks, refunds, and reconciliation.",
                "group": "payments",
                "app_label": "apps.payments",
                "installation_status": "installed",
                "operational_status": "degraded",
                "is_enabled": False,
                "is_critical": True,
                "initialization_status": "pending",
                "api_namespace": "/api/v1/payments/",
                "documentation_reference": "docs/payments/README.md",
                "dependency_codes": ["core", "commerce"],
            }
        )
        self.stdout.write(
            self.style.WARNING(
                f"Registered {module.code}; no provider is configured or enabled."
            )
        )
