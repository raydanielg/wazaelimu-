from django.core.management.base import BaseCommand

from apps.entitlements.models import Entitlement, EntitlementEventInbox


class Command(BaseCommand):
    help = "Report inbox and library projection exceptions; no repairs are destructive."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        pending = EntitlementEventInbox.objects.filter(
            processing_status__in=("received", "failed")
        ).count()
        missing_library = Entitlement.objects.filter(library_entry__isnull=True).count()
        if options["apply"]:
            from apps.entitlements.tasks.processing import (
                process_payment_events_task,
                process_refund_events_task,
                process_resource_events_task,
            )

            process_payment_events_task.delay()
            process_refund_events_task.delay()
            process_resource_events_task.delay()
            self.stdout.write(
                f"queued safe reconciliation: {pending} pending inbox events, "
                f"{missing_library} missing library entries"
            )
            return
        self.stdout.write(
            f"dry-run: {pending} retryable inbox events, {missing_library} missing library entries"
        )
