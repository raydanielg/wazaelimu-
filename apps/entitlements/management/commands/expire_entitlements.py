from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.entitlements.models import Entitlement
from apps.entitlements.services.lifecycle import EntitlementLifecycleService


class Command(BaseCommand):
    help = "Report due entitlement expiries; use --apply to transition them."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--limit", type=int, default=500)

    def handle(self, *args, **options):
        due = Entitlement.objects.filter(
            status="active", valid_until__isnull=False, valid_until__lte=timezone.now()
        )
        count = due.count()
        if not options["apply"]:
            self.stdout.write(f"dry-run: {count} entitlements are due for expiry")
            return
        updated = EntitlementLifecycleService().expire_due(limit=max(1, options["limit"]))
        self.stdout.write(f"expired {updated} entitlements")
