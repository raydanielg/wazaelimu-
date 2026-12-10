from django.core.management.base import BaseCommand

from apps.resources.models import Resource
from apps.sharing_embedding.models import ShareConfiguration
from apps.sharing_embedding.services.sharing import ShareConfigurationService


class Command(BaseCommand):
    help = "Report eligible public resources missing sharing configuration; apply is additive."

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Create missing default configurations. Without this option the command is read-only.",
        )

    def handle(self, *args, **options):
        resources = Resource.objects.filter(
            lifecycle_status="published", visibility_status="public"
        ).exclude(pk__in=ShareConfiguration.objects.values("resource_id"))
        resource_ids = list(resources.values_list("pk", flat=True))
        self.stdout.write(f"Missing configurations: {len(resource_ids)}")
        if not options["apply"]:
            self.stdout.write("Dry run only; pass --apply to create defaults.")
            return
        service = ShareConfigurationService()
        created = sum(service.get_or_create(resource_id)[3] for resource_id in resource_ids)
        self.stdout.write(self.style.SUCCESS(f"Created {created} sharing configurations."))
