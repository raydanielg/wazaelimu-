from django.core.management.base import BaseCommand

from apps.media_management.tasks import cleanup_expired_uploads_task


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        if options["dry_run"]:
            from django.utils import timezone

            from apps.media_management.models import UploadSession

            count = (
                UploadSession.objects.filter(expires_at__lt=timezone.now())
                .exclude(status__in=("completed", "cancelled", "expired"))
                .count()
            )
            self.stdout.write(str({"would_expire": count, "dry_run": True}))
            return
        self.stdout.write(str(cleanup_expired_uploads_task()))
