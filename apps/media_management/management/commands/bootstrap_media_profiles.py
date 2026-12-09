from django.core.management.base import BaseCommand

from apps.media_management.bootstrap import bootstrap_media_management


class Command(BaseCommand):
    def handle(self, *args, **options):
        self.stdout.write(str(bootstrap_media_management()))
