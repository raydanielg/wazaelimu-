from django.core.management.base import BaseCommand

from apps.media_management.models import StorageObject
from apps.media_management.services import StorageService


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        missing = []
        checked = 0
        errors = 0
        objects = list(StorageObject.objects.filter(storage_status="active").iterator())
        for obj in objects:
            checked += 1
            try:
                if (
                    not StorageService()
                    .adapter(obj.storage_provider)
                    .object_exists(obj.private_object_key)
                ):
                    missing.append(str(obj.id))
            except Exception:
                errors += 1
        orphans = 0
        staging_objects = 0
        for provider in sorted({obj.storage_provider for obj in objects} or {"local"}):
            try:
                adapter = StorageService().adapter(provider)
                database_keys = {
                    obj.private_object_key for obj in objects if obj.storage_provider == provider
                }
                provider_keys = set(adapter.list_objects())
                staging_objects += sum(
                    1 for key in provider_keys if key.startswith("staging/uploads/")
                )
                orphans += sum(
                    1
                    for key in provider_keys
                    if key not in database_keys and not key.startswith("staging/uploads/")
                )
            except Exception:
                errors += 1
        report = {
            "checked_objects": checked,
            "missing_objects": len(missing),
            "orphan_objects": orphans,
            "staging_objects": staging_objects,
            "provider_errors": errors,
            "dry_run": options["dry_run"],
        }
        self.stdout.write(str(report))
