from django.conf import settings
from django.db import models

from apps.core.models.base import UUIDTimeStampedModel
from apps.organizations.constants import PUBLISHER_RELATIONSHIP_TYPES, RELATIONSHIP_STATUSES

USER = settings.AUTH_USER_MODEL


class OrganizationPublisherLink(UUIDTimeStampedModel):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="publisher_links"
    )
    publisher_profile = models.ForeignKey(
        "creators.PublisherProfile", on_delete=models.PROTECT, related_name="organization_links"
    )
    relationship_type = models.CharField(
        max_length=60, choices=PUBLISHER_RELATIONSHIP_TYPES, db_index=True
    )
    status = models.CharField(
        max_length=20, choices=RELATIONSHIP_STATUSES, default="pending", db_index=True
    )
    approved_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="approved_organization_publisher_links",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="revoked_organization_publisher_links",
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("organization", "publisher_profile"),
                condition=models.Q(status__in=("pending", "active", "suspended")),
                name="org_publisher_unique_live_link",
            ),
            models.CheckConstraint(
                condition=models.Q(valid_until__isnull=True)
                | models.Q(valid_from__isnull=True)
                | models.Q(valid_until__gt=models.F("valid_from")),
                name="org_publisher_link_valid_window",
            ),
        )
        indexes = (
            models.Index(fields=("organization", "status")),
            models.Index(fields=("publisher_profile", "status")),
        )
