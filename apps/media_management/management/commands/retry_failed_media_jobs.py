from django.core.management.base import BaseCommand

from apps.media_management.models import MediaProcessingJob
from apps.media_management.services import ProcessingService


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--job-id")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        qs = MediaProcessingJob.objects.filter(state="failed", attempts__lt=3)
        if options["job_id"]:
            qs = qs.filter(id=options["job_id"])
        if options["dry_run"]:
            self.stdout.write(str({"eligible_jobs": qs.count(), "dry_run": True}))
            return
        retried = 0
        for job in qs.select_related("media_asset").iterator():
            ProcessingService().process_asset(job.media_asset)
            retried += 1
        self.stdout.write(str({"retried": retried}))
