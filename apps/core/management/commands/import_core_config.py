import json

from django.core.management.base import BaseCommand, CommandError
from django.core.serializers import deserialize
from django.db import transaction


class Command(BaseCommand):
    help = "Import core configuration JSON without overwriting existing records."

    def add_arguments(self, parser):
        parser.add_argument("input", help="Input JSON file path")

    def handle(self, *args, **options):
        try:
            with open(options["input"], encoding="utf-8") as input_file:
                payload = json.load(input_file)
        except (OSError, json.JSONDecodeError) as exc:
            raise CommandError(str(exc)) from exc

        created = 0
        skipped = 0
        with transaction.atomic():
            for obj in deserialize("python", payload):
                model = obj.object.__class__
                key = (
                    getattr(obj.object, "key", None)
                    or getattr(obj.object, "slug", None)
                    or getattr(obj.object, "code", None)
                )
                if hasattr(model, "key") and key:
                    lookup = {"key": key}
                elif hasattr(model, "slug") and key:
                    lookup = {"slug": key}
                elif hasattr(model, "code") and key:
                    lookup = {"code": key}
                elif hasattr(model, "module") and hasattr(model, "depends_on"):
                    lookup = {"module": obj.object.module, "depends_on": obj.object.depends_on}
                else:
                    lookup = {"pk": obj.object.pk}
                if model.objects.filter(**lookup).exists():
                    skipped += 1
                    continue
                obj.save()
                created += 1
        self.stdout.write(
            self.style.SUCCESS(f"Import completed. created={created} skipped_existing={skipped}")
        )
