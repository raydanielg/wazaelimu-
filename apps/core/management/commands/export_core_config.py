import json

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.core.serializers import serialize


class Command(BaseCommand):
    help = "Export non-sensitive core configuration as JSON."

    def add_arguments(self, parser):
        parser.add_argument("output", help="Output JSON file path")

    def handle(self, *args, **options):
        objects = []
        for model in (
            "core.settingcategory",
            "core.platformsetting",
            "core.featureflag",
            "core.moduleregistry",
            "core.moduledependency",
            "core.platformpolicy",
        ):
            objects.extend(serialize("python", apps.get_model(model).objects.all()))
        safe_objects = []
        for item in objects:
            fields = item.get("fields", {})
            if fields.get("is_sensitive"):
                fields["current_value"] = {"redacted": True}
                fields["default_value"] = {"redacted": True}
            safe_objects.append(item)
        try:
            with open(options["output"], "w", encoding="utf-8") as output_file:
                json.dump(safe_objects, output_file, indent=2, default=str)
        except OSError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS(f"Exported {len(safe_objects)} configuration objects.")
        )
