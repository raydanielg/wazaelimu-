from django.core.management.base import BaseCommand

from apps.commerce.models import Order, OrderStatusHistory


class Command(BaseCommand):
    help = "Check Commerce order totals, item currencies, and status history."

    def handle(self, *args, **options):
        failures = []
        orders_checked = 0
        for order in Order.objects.prefetch_related("items", "status_history").iterator():
            orders_checked += 1
            items = list(order.items.all())
            item_total = sum((item.line_subtotal for item in items), start=0)
            if item_total != order.total_amount:
                failures.append(f"{order.order_reference}: item total does not reconcile")
            if order.subtotal_amount - order.discount_amount != order.total_amount:
                failures.append(f"{order.order_reference}: order price breakdown does not reconcile")
            if item_total + order.discount_amount != order.subtotal_amount:
                failures.append(f"{order.order_reference}: item subtotal does not reconcile")
            if any(item.currency != order.currency for item in items):
                failures.append(f"{order.order_reference}: item currency mismatch")
            if not OrderStatusHistory.objects.filter(order=order).exists():
                failures.append(f"{order.order_reference}: missing status history")

        self.stdout.write(f"Orders checked: {orders_checked}")
        if failures:
            for failure in failures:
                self.stderr.write(self.style.ERROR(failure))
            raise SystemExit(1)
        self.stdout.write(self.style.SUCCESS("Commerce integrity checks passed."))
