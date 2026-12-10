from django.core.management.base import BaseCommand

from apps.core.services.module_registry_service import ModuleRegistryService


class Command(BaseCommand):
    help = "Register Commerce in Core without enabling commercial checkout."

    def handle(self, *args, **options):
        module = ModuleRegistryService().register_module(
            {
                "code": "commerce",
                "name": "Commerce & Order Management",
                "description": "Checkout, pricing snapshots, orders, and purchase history.",
                "group": "commerce",
                "app_label": "apps.commerce",
                "installation_status": "installed",
                "operational_status": "degraded",
                "is_enabled": False,
                "is_critical": False,
                "initialization_status": "pending",
                "api_namespace": "/api/v1/commerce/",
                "documentation_reference": "docs/commerce/README.md",
                "dependency_codes": ["core"],
            }
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Registered {module.code}; checkout remains disabled pending integrations."
            )
        )
