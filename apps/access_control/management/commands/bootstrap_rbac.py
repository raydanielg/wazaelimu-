from django.core.management.base import BaseCommand

from apps.access_control.bootstrap import bootstrap_rbac


class Command(BaseCommand):
    help = "Idempotently bootstrap the Module 03 RBAC registry, scopes and system roles."

    def handle(self, *args, **options):
        result = bootstrap_rbac()
        self.stdout.write(self.style.SUCCESS(
            "RBAC bootstrap complete: "
            f"permissions_created={result['permissions']} roles_created={result['roles']} "
            f"role_permissions_added={result['role_permissions']} scopes_created={result['scopes']}"
        ))
