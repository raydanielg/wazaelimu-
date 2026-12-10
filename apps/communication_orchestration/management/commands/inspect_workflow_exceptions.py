from django.core.management.base import BaseCommand

from apps.communication_orchestration.models import WorkflowEventInbox


class Command(BaseCommand):
    help = "Read-only list of failed/conflicting trusted source event receipts."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = max(1, min(options["limit"], 1000))
        rows = WorkflowEventInbox.objects.filter(
            status__in=("failed", "conflict")
        ).order_by("-received_at")[:limit]
        for row in rows:
            self.stdout.write(
                f"{row.id} source={row.source_module} event={row.event_type} "
                f"event_id={row.source_event_id} state={row.status} "
                f"failure={row.failure_code} correlation={row.correlation_id}"
            )
