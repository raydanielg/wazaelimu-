from django.core.management.base import BaseCommand

from apps.media_management.models import MediaAsset
from apps.media_management.services import ProcessingService


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        eligible = MediaAsset.objects.filter(
            security_status="clean", lifecycle_status__in=("ready", "validating")
        )
        if options["dry_run"]:
            self.stdout.write(str({"eligible_assets": eligible.count(), "dry_run": True}))
            return
        count = 0
        for asset in eligible.iterator():
            ProcessingService().process_asset(asset)
            count += 1
        self.stdout.write(str({"processed": count}))
