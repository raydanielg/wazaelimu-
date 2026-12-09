from django.core.management.base import BaseCommand

from apps.organizations.bootstrap import bootstrap_organizations


class Command(BaseCommand):
    help = "Bootstrap Module 06 organization/institution permissions, scopes, role templates, policies and module registry metadata."

    def handle(self, *args, **options):
        result = bootstrap_organizations()
        self.stdout.write(self.style.SUCCESS(f"Module 06 bootstrap completed: {result}"))
