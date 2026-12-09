from django.core.management.base import BaseCommand

from apps.creators.bootstrap import bootstrap_creator_management


class Command(BaseCommand):
    help = "Bootstrap Module 05 creator and publisher permissions, scopes, roles and policies."

    def handle(self, *args, **options):
        result = bootstrap_creator_management()
        self.stdout.write(self.style.SUCCESS(f"Creator management bootstrap complete: {result}"))
