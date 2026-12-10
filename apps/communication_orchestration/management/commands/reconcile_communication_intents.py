from django.core.management.base import BaseCommand

from apps.communication_orchestration.models import CommunicationIntent
from apps.communication_orchestration.services.intents import CommunicationIntentService


class Command(BaseCommand):
    help = "Inspect pending Module 07 handoffs; only --apply attempts pending intents."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = max(1, min(options["limit"], 1000))
        pending = CommunicationIntent.objects.filter(integration_status="pending").count()
        blocked = CommunicationIntent.objects.filter(integration_status="blocked").count()
        retryable = CommunicationIntent.objects.filter(
            integration_status="retryable_failure"
        ).count()
        self.stdout.write(
            f"Pending: {pending}; blocked: {blocked}; retryable failures: {retryable}."
        )
        if options["apply"]:
            processed = CommunicationIntentService().process_pending(limit)
            self.stdout.write(f"Attempted {processed} pending handoffs.")
        else:
            self.stdout.write("Dry run: no intent state changed.")
