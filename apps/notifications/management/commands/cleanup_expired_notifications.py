from django.core.management.base import BaseCommand

from apps.notifications.tasks.cleanup_tasks import cleanup_expired


class Command(BaseCommand):
    def handle(self, *a, **k):
        self.stdout.write(self.style.SUCCESS(str(cleanup_expired())))
