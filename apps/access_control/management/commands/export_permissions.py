import json

from django.core.management.base import BaseCommand

from apps.access_control.models import Permission, Role


class Command(BaseCommand):
    help = "Export the RBAC permission catalog and role-permission matrix as JSON."

    def add_arguments(self, parser):
        parser.add_argument("--output", help="Optional output file path.")

    def handle(self, *args, **options):
        payload = {
            "permissions": list(Permission.objects.order_by("code").values("code", "name", "module_code", "resource_type", "action", "is_sensitive", "is_active")),
            "roles": [
                {
                    "code": role.code,
                    "name": role.name,
                    "role_type": role.role_type,
                    "is_privileged": role.is_privileged,
                    "permissions": sorted(role.role_permissions.values_list("permission__code", flat=True)),
                }
                for role in Role.objects.prefetch_related("role_permissions").order_by("display_order", "code")
            ],
        }
        rendered = json.dumps(payload, indent=2)
        if options.get("output"):
            with open(options["output"], "w") as handle:
                handle.write(rendered + "\n")
        else:
            self.stdout.write(rendered)
