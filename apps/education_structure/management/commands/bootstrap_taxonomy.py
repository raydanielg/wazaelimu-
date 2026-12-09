from django.core.management.base import BaseCommand

from apps.education_structure.bootstrap import bootstrap_education_structure


class Command(BaseCommand):
    def handle(self, *a, **k):
        self.stdout.write(self.style.SUCCESS(str(bootstrap_education_structure())))
