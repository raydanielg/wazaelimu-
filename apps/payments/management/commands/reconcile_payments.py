from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.payments.models import (
    PaymentAttempt,
    PaymentReconciliationException,
)


class Command(BaseCommand):
    help = "Report unresolved/old payment attempts; optionally create exception records."

    def add_arguments(self, parser):
        parser.add_argument("--age-minutes", type=int, default=15)
        parser.add_argument("--limit", type=int, default=500)
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        age = max(1, options["age_minutes"])
        limit = min(max(1, options["limit"]), 5000)
        cutoff = timezone.now() - timedelta(minutes=age)
        attempts = list(
            PaymentAttempt.objects.filter(
                status__in=("initiating", "pending", "processing"),
                created_at__lte=cutoff,
            )
            .order_by("created_at")
            .only("id", "public_reference", "amount", "currency", "status")[:limit]
        )
        self.stdout.write(
            f"Candidates: {len(attempts)}; mode: {'apply exceptions' if options['apply'] else 'dry-run'}"
        )
        for attempt in attempts:
            self.stdout.write(
                f"{attempt.public_reference} {attempt.status} {attempt.amount} {attempt.currency}"
            )
            if options["apply"]:
                PaymentReconciliationException.objects.get_or_create(
                    payment_attempt=attempt,
                    exception_type="provider_timeout_unresolved",
                    status="open",
                    defaults={"amount": attempt.amount, "currency": attempt.currency},
                )
