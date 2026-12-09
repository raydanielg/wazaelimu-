import csv
import sys

from django.core.management.base import BaseCommand

from apps.resources.models import Resource


class Command(BaseCommand):
    def handle(self, *a, **k):
        w = csv.writer(sys.stdout)
        w.writerow(
            [
                "public_id",
                "title",
                "owner_type",
                "owner_id",
                "status",
                "pricing_mode",
                "amount",
                "currency",
            ]
        )
        for r in Resource.objects.all():
            w.writerow(
                [
                    r.public_id,
                    r.title,
                    r.owner_type,
                    r.owner_id,
                    r.lifecycle_status,
                    r.pricing_mode,
                    r.proposed_price_amount,
                    r.currency,
                ]
            )
