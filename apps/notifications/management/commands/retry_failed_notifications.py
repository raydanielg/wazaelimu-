from django.core.management.base import BaseCommand

from apps.notifications.services.retry_service import RetryService


class Command(BaseCommand):
    def handle(self, *a, **k):
        self.stdout.write(
            self.style.SUCCESS(str({"retried": len(RetryService().retry_eligible())}))
        )
