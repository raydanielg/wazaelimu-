from django.core.management.base import BaseCommand

from apps.notifications.bootstrap import bootstrap_notifications


class Command(BaseCommand):
    def handle(self, *a, **k):
        self.stdout.write(self.style.SUCCESS(str(bootstrap_notifications())))
