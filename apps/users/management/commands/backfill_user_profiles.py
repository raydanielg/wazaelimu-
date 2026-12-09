from django.core.management.base import BaseCommand

from apps.identity.models import User
from apps.users.services.profile_service import ProfileInitializationService


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        service = ProfileInitializationService()
        count = 0
        for user in User.objects.iterator():
            if not hasattr(user, "profile"):
                count += 1
                if not options["dry_run"]:
                    service.initialize(user)
        action = "would initialize" if options["dry_run"] else "initialized"
        self.stdout.write(self.style.SUCCESS(f"{action} {count} profiles"))
