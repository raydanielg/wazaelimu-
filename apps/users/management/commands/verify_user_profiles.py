from django.core.management.base import BaseCommand

from apps.identity.models import User
from apps.users.models import ProfilePrivacySetting, UserPreference, UserProfile


class Command(BaseCommand):
    def handle(self, *a, **k):
        total = User.objects.count()
        missing = total - UserProfile.objects.count()
        if missing:
            self.stderr.write(self.style.ERROR(f"missing profiles: {missing}"))
            raise SystemExit(1)
        self.stdout.write(
            self.style.SUCCESS(
                f"User profile verification passed: users={total} preferences={UserPreference.objects.count()} privacy={ProfilePrivacySetting.objects.count()}"
            )
        )
