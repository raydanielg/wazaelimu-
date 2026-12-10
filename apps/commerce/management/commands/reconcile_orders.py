from django.core.management.base import BaseCommand
from django.db.models import Count

from apps.commerce.models import Order


class Command(BaseCommand):
    help = "Report order integration and reconciliation conditions; does not mutate records."

    def add_arguments(self, parser):
        parser.add_argument("--order-reference")
        parser.add_argument("--limit", type=int, default=500)

    def handle(self, *args, **options):
        limit = min(max(options["limit"], 1), 5000)
        queryset = Order.objects.annotate(item_count=Count("items")).order_by("created_at")
        if options["order_reference"]:
            queryset = queryset.filter(order_reference=options["order_reference"])
        anomalies = []
        for order in queryset[:limit]:
            if order.status == "pending_payment" and not order.payment_references.exists():
                anomalies.append((order.order_reference, "pending_without_payment_attempt"))
            if order.reconciliation_required:
                anomalies.append((order.order_reference, "payment_or_refund_reconciliation_required"))
            if order.status == "paid" and not order.outbox_events.filter(
                event_type="commerce.order.paid"
            ).exists():
                anomalies.append((order.order_reference, "paid_event_missing"))
        if not anomalies:
            self.stdout.write("No reportable order discrepancies found.")
            return
        for reference, reason in anomalies:
            self.stdout.write(f"{reference}\t{reason}")
        self.stdout.write(
            self.style.WARNING(
                f"Report-only: {len(anomalies)} findings. No orders or external records changed."
            )
        )
