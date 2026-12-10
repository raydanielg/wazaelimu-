from django.core.management.base import BaseCommand

from apps.commerce.models import OrderItem
from apps.entitlements.integrations.commerce import CommerceIntegration
from apps.entitlements.models import Entitlement, EntitlementIntegrationException
from apps.entitlements.services.library import LibraryProjectionService


class Command(BaseCommand):
    help = "Rebuild My Library from entitlement and Commerce snapshots; dry-run by default."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--limit", type=int, default=1000)

    def handle(self, *args, **options):
        entitlements = Entitlement.objects.order_by("created_at")[: max(1, options["limit"])]
        if not options["apply"]:
            missing = sum(not hasattr(item, "library_entry") for item in entitlements)
            self.stdout.write(f"dry-run: {missing} library entries would be rebuilt")
            return
        projector = LibraryProjectionService()
        rebuilt = 0
        for entitlement in entitlements:
            item = OrderItem.objects.filter(pk=entitlement.source_order_item_id).first()
            if not item:
                EntitlementIntegrationException.objects.create(
                    source_module="commerce",
                    exception_type="library_rebuild_source_missing",
                    safe_details={"entitlement_id": str(entitlement.pk)},
                )
                continue
            snapshot = CommerceIntegration.resource_item_snapshot(item)
            projector.sync_entitlement(
                entitlement,
                order_item=item,
                title=snapshot["resource_title"],
                creator_name=snapshot["creator_display_name"],
                resource_format=snapshot["resource_format"],
            )
            rebuilt += 1
        self.stdout.write(f"rebuilt {rebuilt} library entries")
