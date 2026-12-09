from django.core.management.base import BaseCommand

from apps.moderation.bootstrap import bootstrap_moderation


class Command(BaseCommand):
    def handle(self, *args, **options):
        self.stdout.write(str(bootstrap_moderation()))
