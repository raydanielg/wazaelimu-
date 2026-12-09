from django.core.management.base import BaseCommand, CommandError

from apps.organizations.services.hierarchy_service import HierarchyService


class Command(BaseCommand):
    help = "Validate organization/legal-entity/institution/branch hierarchy integrity."

    def handle(self, *args, **options):
        report = HierarchyService().integrity_report()
        self.stdout.write(str(report))
        if not report["valid"]:
            raise CommandError("Organization hierarchy integrity validation failed.")
        self.stdout.write(self.style.SUCCESS("Organization hierarchy integrity validation passed."))
