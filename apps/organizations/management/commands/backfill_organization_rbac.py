from django.core.management.base import BaseCommand

from apps.organizations.tasks.maintenance_tasks import backfill_organization_scope_assignments


class Command(BaseCommand):
    help = "Backfill missing scoped RBAC assignments for active Module 06 memberships."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        result = backfill_organization_scope_assignments(dry_run=options["dry_run"])
        self.stdout.write(self.style.SUCCESS(f"Backfill completed: {result}"))
