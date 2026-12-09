from django.core.management.base import BaseCommand

from apps.users.bootstrap import bootstrap_user_profiles


class Command(BaseCommand):
    def handle(self, *a, **k):
        r = bootstrap_user_profiles()
        self.stdout.write(
            self.style.SUCCESS(
                f"User profile bootstrap complete: {r['permissions_created']} permissions created"
            )
        )
