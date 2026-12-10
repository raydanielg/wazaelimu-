from decimal import Decimal

from apps.creators.models import CreatorProfile, PublisherProfile
from apps.resources.models import Resource


class ResourceIneligible(Exception):
    pass


class ResourceAdapter:
    """Trusted in-process boundary to Module 09 and Module 05 records."""

    def get_purchase_snapshot(self, resource_reference, *, for_update=False):
        resource_query = Resource.objects
        if for_update:
            resource_query = resource_query.select_for_update()
        try:
            resource = (
                resource_query.select_related("resource_type", "current_published_version")
                .get(pk=resource_reference)
            )
        except (Resource.DoesNotExist, ValueError) as exc:
            raise ResourceIneligible("Resource is unavailable for purchase.") from exc

        version = resource.current_published_version
        if (
            resource.lifecycle_status != "published"
            or resource.visibility_status != "public"
            or version is None
            or version.version_status != "published"
        ):
            raise ResourceIneligible("Resource is unavailable for purchase.")
        if resource.pricing_mode != "paid" or Decimal(resource.proposed_price_amount) <= 0:
            raise ResourceIneligible("Resource does not have an eligible paid price.")
        if len(resource.currency) != 3 or not resource.currency.isalpha():
            raise ResourceIneligible("Resource currency is invalid.")

        creator = None
        creator_reference = resource.primary_creator_profile_id
        publisher_reference = None
        publisher_name = ""
        if resource.owner_type == "creator":
            creator_reference = creator_reference or resource.owner_id
            try:
                creator_query = CreatorProfile.objects
                if for_update:
                    creator_query = creator_query.select_for_update()
                creator = creator_query.get(pk=creator_reference)
            except (CreatorProfile.DoesNotExist, ValueError) as exc:
                raise ResourceIneligible("Resource owner is not eligible to sell.") from exc
            if (
                creator.operational_status != "active"
                or creator.verification_status != "verified"
                or creator.application_status != "approved"
            ):
                raise ResourceIneligible("Resource owner is not eligible to sell.")
        elif resource.owner_type == "publisher":
            try:
                publisher_query = PublisherProfile.objects
                if for_update:
                    publisher_query = publisher_query.select_for_update()
                publisher = publisher_query.get(pk=resource.owner_id)
            except (PublisherProfile.DoesNotExist, ValueError) as exc:
                raise ResourceIneligible("Resource owner is not eligible to sell.") from exc
            if (
                publisher.operational_status != "active"
                or publisher.verification_status != "verified"
                or publisher.application_status != "approved"
            ):
                raise ResourceIneligible("Resource owner is not eligible to sell.")
            publisher_reference = publisher.id
            publisher_name = publisher.public_publisher_name
        else:
            raise ResourceIneligible("Resource owner type is not eligible for commerce.")

        return {
            "resource_reference": resource.id,
            "resource_version_reference": version.id,
            "title": version.title_snapshot or resource.title,
            "resource_type": resource.resource_type.code,
            "owner_type": resource.owner_type,
            "owner_reference": resource.owner_id,
            "creator_reference": creator_reference,
            "creator_display_name": creator.public_creator_name if creator else "",
            "publisher_reference": publisher_reference,
            "publisher_name": publisher_name,
            "amount": Decimal(resource.proposed_price_amount),
            "currency": resource.currency.upper(),
            "pricing_mode": resource.pricing_mode,
        }
