from apps.entitlements.integrations.resources import ResourceIntegration as AvailabilityReader
from apps.resources.models import (
    Resource,
    ResourceContributor,
    ResourceSlugHistory,
)


class ShareResourceIntegration:
    def __init__(self, *, availability=None):
        self.availability_reader = availability or AvailabilityReader()

    def public_resource(self, resource_id):
        resource = (
            Resource.objects.select_related("resource_type", "current_published_version")
            .filter(pk=resource_id)
            .first()
        )
        if resource is None:
            return None, None
        version = resource.current_published_version
        availability = self.availability_reader.availability(
            resource.pk, version.pk if version else None
        )
        if not availability["available"]:
            return resource, None
        return resource, self.metadata(resource, version, availability)

    def metadata(self, resource, version, availability=None):
        snapshot = version.metadata_snapshot or {}
        contributor = (
            ResourceContributor.objects.filter(resource_id=resource.pk)
            .order_by("display_order")
            .first()
        )
        return {
            "resource_id": str(resource.pk),
            "resource_public_id": resource.public_id,
            "resource_version_id": str(version.pk),
            "slug": resource.slug,
            "title": version.title_snapshot,
            "description": snapshot.get("short_description")
            or version.description_snapshot,
            "resource_type": resource.resource_type.code,
            "language_code": snapshot.get("language_code", resource.language_code),
            "creator_display_name": contributor.display_name_snapshot if contributor else "",
            "availability": availability,
        }

    def resolve_slug(self, slug):
        resource = (
            Resource.objects.select_related("resource_type", "current_published_version")
            .filter(slug=slug)
            .first()
        )
        is_legacy = False
        if resource is None:
            history = (
                ResourceSlugHistory.objects.select_related("resource")
                .filter(old_slug=slug)
                .first()
            )
            resource = history.resource if history else None
            is_legacy = resource is not None
        if resource is None:
            return None, None, False
        resource, metadata = self.public_resource(resource.pk)
        return resource, metadata, is_legacy

    @staticmethod
    def creator_can_manage(user, resource):
        from apps.resources.services import ResourceService

        return ResourceService().ownership.owns(user, resource)
