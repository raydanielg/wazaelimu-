from django.db.models import Q
from django.utils import timezone

from apps.entitlements.integrations.resources import ResourceIntegration
from apps.entitlements.models import LibraryEntry


class LibraryProjectionService:
    def __init__(self, *, resources=None):
        self.resources = resources or ResourceIntegration()

    def sync_entitlement(self, entitlement, *, order_item, title, creator_name, resource_format):
        availability = self.resources.availability(
            entitlement.resource_id, entitlement.resource_version_id
        )
        permissions = list(
            entitlement.permissions.filter(enabled=True)
            .order_by("access_type")
            .values_list("access_type", flat=True)
        )
        entry, _ = LibraryEntry.objects.update_or_create(
            entitlement=entitlement,
            defaults={
                "owner": entitlement.owner,
                "resource_id": entitlement.resource_id,
                "resource_version_id": entitlement.resource_version_id,
                "source_order_id": entitlement.source_order_id,
                "source_order_item_id": entitlement.source_order_item_id,
                "resource_title_snapshot": title[:240],
                "normalized_title": " ".join(title.lower().split())[:240],
                "creator_display_name_snapshot": creator_name[:180],
                "resource_format_snapshot": resource_format[:100],
                "thumbnail_reference": availability["thumbnail_reference"],
                "purchase_date": entitlement.granted_at,
                "access_status": entitlement.status,
                "available_access_types": permissions,
                "resource_visibility_status": availability["visibility_status"],
                "resource_lifecycle_status": availability["lifecycle_status"],
                "last_synced_at": timezone.now(),
            },
        )
        return entry

    def refresh_page(self, entries):
        resource_ids = {entry.resource_id for entry in entries}
        records = {}
        for resource_id in resource_ids:
            records[resource_id] = self.resources.availability(resource_id)
        now = timezone.now()
        for entry in entries:
            record = records.get(entry.resource_id)
            entitlement = entry.entitlement
            status = entitlement.status
            if status == "active" and entitlement.valid_until and entitlement.valid_until <= now:
                status = "expired"
            if status == "active" and entitlement.valid_from > now:
                status = "scheduled"
            entry.access_status = status
            entry.resource_visibility_status = (
                record["visibility_status"] if record else "missing"
            )
            entry.resource_lifecycle_status = (
                record["lifecycle_status"] if record else "missing"
            )
            entry.available_access_types = (
                list(
                    entitlement.permissions.filter(enabled=True)
                    .order_by("access_type")
                    .values_list("access_type", flat=True)
                )
                if status == "active"
                else []
            )
            entry.last_synced_at = now
        if entries:
            LibraryEntry.objects.bulk_update(
                entries,
                (
                    "access_status",
                    "resource_visibility_status",
                    "resource_lifecycle_status",
                    "available_access_types",
                    "last_synced_at",
                ),
            )
        return entries


class MyLibraryService:
    def __init__(self, *, projector=None):
        self.projector = projector or LibraryProjectionService()

    def list_for_user(self, owner, filters=None):
        filters = filters or {}
        query = LibraryEntry.objects.filter(owner=owner).select_related(
            "entitlement", "owner"
        )
        if search := str(filters.get("search") or "").strip()[:120]:
            query = query.filter(
                Q(normalized_title__icontains=search.lower())
                | Q(creator_display_name_snapshot__icontains=search)
            )
        if resource_type := filters.get("resource_type"):
            query = query.filter(resource_format_snapshot=resource_type[:100])
        if status := filters.get("status"):
            now = timezone.now()
            if status == "expired":
                query = query.filter(
                    Q(entitlement__status="expired")
                    | Q(
                        entitlement__status="active",
                        entitlement__valid_until__isnull=False,
                        entitlement__valid_until__lte=now,
                    )
                )
            elif status == "active":
                query = query.filter(
                    entitlement__status="active",
                    entitlement__valid_from__lte=now,
                ).filter(
                    Q(entitlement__valid_until__isnull=True)
                    | Q(entitlement__valid_until__gt=now)
                )
            else:
                query = query.filter(entitlement__status=status)
        if creator := str(filters.get("creator") or "").strip()[:180]:
            query = query.filter(creator_display_name_snapshot__icontains=creator)
        ordering = filters.get("ordering")
        if ordering == "title":
            query = query.order_by("normalized_title", "id")
        else:
            query = query.order_by("-purchase_date", "id")
        return query

    def get_for_user(self, owner, entry_id):
        return (
            LibraryEntry.objects.filter(owner=owner, pk=entry_id)
            .select_related("entitlement")
            .first()
        )
