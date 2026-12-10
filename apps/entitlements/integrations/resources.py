from apps.moderation.models import TakedownCase
from apps.resources.models import (
    Resource,
    ResourceMediaReference,
    ResourceVersion,
)


class ResourceIntegration:
    """Narrow read-only contract to Modules 09, 10 and 11."""

    def availability(self, resource_id, version_id=None):
        resource = (
            Resource.objects.select_related(
                "resource_type", "current_published_version"
            )
            .filter(pk=resource_id)
            .first()
        )
        if resource is None:
            return {
                "exists": False,
                "available": False,
                "lifecycle_status": "missing",
                "visibility_status": "missing",
                "title": "",
                "format": "",
                "thumbnail_reference": None,
            }
        version = None
        if version_id:
            version = ResourceVersion.objects.filter(
                pk=version_id, resource_id=resource.pk
            ).first()
        elif resource.current_published_version_id:
            version = resource.current_published_version
        takedown = TakedownCase.objects.filter(
            resource_id=resource.pk,
            restriction_status="restricted",
        )
        if version_id:
            takedown = takedown.filter(
                models_q_version(version_id)
            )
        restricted = takedown.exists()
        version_usable = bool(
            version
            and version.version_status in {"published", "superseded"}
            and (not version_id or str(version.pk) == str(version_id))
        )
        available = bool(
            resource.lifecycle_status == "published"
            and resource.visibility_status == "public"
            and resource.current_published_version_id
            and version_usable
            and not restricted
        )
        thumbnail = None
        if version:
            thumbnail = (
                ResourceMediaReference.objects.filter(
                    resource_version=version,
                    media_role__in=("cover", "thumbnail", "preview"),
                )
                .order_by("-is_primary", "display_order")
                .values_list("media_asset_id", flat=True)
                .first()
            )
        return {
            "exists": True,
            "available": available,
            "lifecycle_status": resource.lifecycle_status,
            "visibility_status": "restricted" if restricted else resource.visibility_status,
            "resource_version_id": version.pk if version else None,
            "version_status": version.version_status if version else "missing",
            "title": version.title_snapshot if version else resource.title,
            "format": resource.resource_type.code,
            "thumbnail_reference": thumbnail,
        }

    def media_context(self, media_asset_id, resource_id=None, resource_version_id=None):
        references = ResourceMediaReference.objects.filter(media_asset_id=media_asset_id)
        if resource_id:
            references = references.filter(resource_version__resource_id=resource_id)
        if resource_version_id:
            references = references.filter(resource_version_id=resource_version_id)
        rows = list(
            references.values_list(
                "resource_version__resource_id", "resource_version_id"
            ).distinct()[:2]
        )
        if len(rows) != 1:
            return None
        return {"resource_id": rows[0][0], "resource_version_id": rows[0][1]}


def models_q_version(version_id):
    from django.db.models import Q

    return Q(resource_version_id__isnull=True) | Q(resource_version_id=version_id)
