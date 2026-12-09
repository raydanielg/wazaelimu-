from django.core.management.base import BaseCommand

from apps.resources.bootstrap import bootstrap_resources


class Command(BaseCommand):
    def handle(self, *a, **k):
        self.stdout.write(self.style.SUCCESS(str(bootstrap_resources())))
