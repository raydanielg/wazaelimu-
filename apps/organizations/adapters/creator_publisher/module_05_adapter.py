from apps.creators.models import CreatorProfile, PublisherProfile

from .base import CreatorPublisherAdapter


class Module05CreatorPublisherAdapter(CreatorPublisherAdapter):
    def get_publisher(self, publisher_id):
        return PublisherProfile.objects.filter(id=publisher_id).first()

    def get_creator(self, creator_id):
        return CreatorProfile.objects.filter(id=creator_id).first()

    def publisher_linkable(self, publisher):
        return bool(
            publisher
            and publisher.operational_status in {"active", "restricted"}
            and publisher.application_status == "approved"
        )

    def creator_affiliatable(self, creator):
        return bool(
            creator
            and creator.operational_status in {"active", "restricted"}
            and creator.application_status == "approved"
        )
