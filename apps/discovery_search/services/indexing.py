from django.contrib.postgres.search import SearchVector
from django.db import transaction
from django.utils import timezone

from apps.discovery_search.models import ResourceSearchDocument
from apps.entitlements.integrations.resources import ResourceIntegration
from apps.moderation.models import TakedownCase
from apps.resources.models import Resource, ResourceContributor

VECTOR = (
    SearchVector("title", weight="A", config="simple")
    + SearchVector("subject_text", weight="B", config="simple")
    + SearchVector("category_text", weight="B", config="simple")
    + SearchVector("tags_text", weight="B", config="simple")
    + SearchVector("creator_display_name", weight="B", config="simple")
    + SearchVector("curriculum_text", weight="B", config="simple")
    + SearchVector("education_level_text", weight="B", config="simple")
    + SearchVector("resource_type_code", weight="B", config="simple")
    + SearchVector("short_description", weight="C", config="simple")
    + SearchVector("description", weight="D", config="simple")
)


class SearchIndexService:
    def __init__(self, *, availability=None):
        self.availability = availability or ResourceIntegration()

    @transaction.atomic
    def index_resource(self, resource_id):
        resource = (
            Resource.objects.select_related("resource_type", "current_published_version")
            .filter(pk=resource_id)
            .first()
        )
        if not resource:
            ResourceSearchDocument.objects.filter(resource_id=resource_id).delete()
            return False

        version = resource.current_published_version
        available = self.availability.availability(resource.pk, version.pk if version else None)
        if (
            resource.lifecycle_status != "published"
            or resource.visibility_status != "public"
            or not version
            or version.version_status != "published"
            or not available["available"]
        ):
            ResourceSearchDocument.objects.filter(resource_id=resource.pk).delete()
            return False

        taxonomy = version.taxonomy_snapshot or {}
        metadata = version.metadata_snapshot or {}
        pricing = version.pricing_snapshot or {}
        contributor = (
            ResourceContributor.objects.filter(resource_id=resource.pk)
            .order_by("display_order")
            .first()
        )

        def label(key):
            return (taxonomy.get(key) or {}).get("label", "")

        context = {
            "resource_version_id": version.pk,
            "public_id": resource.public_id,
            "slug": resource.slug,
            "title": version.title_snapshot,
            "normalized_title": " ".join(version.title_snapshot.casefold().split()),
            "short_description": metadata.get("short_description", ""),
            "description": version.description_snapshot,
            "resource_type_code": resource.resource_type.code,
            "category_id": (taxonomy.get("category") or {}).get("id"),
            "category_text": label("category"),
            "subject_id": (taxonomy.get("subject") or {}).get("id"),
            "subject_text": label("subject"),
            "education_level_id": (taxonomy.get("education_level") or {}).get("id"),
            "education_level_text": label("education_level"),
            "curriculum_version_id": (taxonomy.get("curriculum_version") or {}).get("id"),
            "curriculum_text": label("curriculum_version"),
            "tags_text": " ".join(
                item.get("label", "") for item in taxonomy.get("tags", []) if isinstance(item, dict)
            ),
            "creator_display_name": contributor.display_name_snapshot if contributor else "",
            "language_code": metadata.get("language_code", resource.language_code),
            "pricing_mode": pricing.get("pricing_mode", resource.pricing_mode),
            "price_amount": pricing.get("amount", str(resource.proposed_price_amount)),
            "currency": pricing.get("currency", resource.currency),
            "first_published_at": version.published_at or resource.first_published_at,
            "thumbnail_reference": available["thumbnail_reference"],
            "source_updated_at": resource.updated_at,
            "indexed_at": timezone.now(),
        }
        document, _ = ResourceSearchDocument.objects.update_or_create(
            resource=resource,
            defaults=context,
        )
        ResourceSearchDocument.objects.filter(pk=document.pk).update(search_vector=VECTOR)
        return True

    def remove_resource(self, resource_id):
        return ResourceSearchDocument.objects.filter(resource_id=resource_id).delete()[0] > 0

    def rebuild(self, *, limit=None):
        query = Resource.objects.filter(
            lifecycle_status="published", visibility_status="public"
        ).order_by("id")
        if limit:
            query = query[:limit]
        indexed = 0
        checked = 0
        for resource_id in query.values_list("id", flat=True).iterator(chunk_size=200):
            indexed += int(self.index_resource(resource_id))
            checked += 1
        return {"checked": checked, "indexed": indexed}

    def reconcile(self, *, limit=None):
        eligible = Resource.objects.filter(
            lifecycle_status="published",
            visibility_status="public",
            current_published_version__version_status="published",
        ).order_by("id")
        restricted_ids = TakedownCase.objects.filter(restriction_status="restricted").values_list(
            "resource_id", flat=True
        )
        eligible = eligible.exclude(id__in=restricted_ids)
        eligible_ids = list(eligible.values_list("id", flat=True))
        missing_query = eligible_ids[:limit] if limit else eligible_ids
        missing = [
            rid
            for rid in missing_query
            if not ResourceSearchDocument.objects.filter(resource_id=rid).exists()
        ]
        stale_ids = list(
            ResourceSearchDocument.objects.exclude(resource_id__in=eligible_ids).values_list(
                "resource_id", flat=True
            )
        )
        return {"missing": missing, "stale": stale_ids}
