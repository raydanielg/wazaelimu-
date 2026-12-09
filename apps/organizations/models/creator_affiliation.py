from django.conf import settings
from django.db import models

from apps.core.models.base import UUIDTimeStampedModel
from apps.organizations.constants import CREATOR_AFFILIATION_TYPES, RELATIONSHIP_STATUSES

USER = settings.AUTH_USER_MODEL


class OrganizationCreatorAffiliation(UUIDTimeStampedModel):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="creator_affiliations"
    )
    creator_profile = models.ForeignKey(
        "creators.CreatorProfile",
        on_delete=models.PROTECT,
        related_name="organization_affiliations",
    )
    affiliation_type = models.CharField(
        max_length=60, choices=CREATOR_AFFILIATION_TYPES, db_index=True
    )
    status = models.CharField(
        max_length=20, choices=RELATIONSHIP_STATUSES, default="pending", db_index=True
    )
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="created_organization_creator_affiliations",
    )
    approved_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="approved_organization_creator_affiliations",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="revoked_organization_creator_affiliations",
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("organization", "creator_profile"),
                condition=models.Q(status__in=("pending", "active", "suspended")),
                name="org_creator_unique_live_affiliation",
            ),
            models.CheckConstraint(
                condition=models.Q(valid_until__isnull=True)
                | models.Q(valid_from__isnull=True)
                | models.Q(valid_until__gt=models.F("valid_from")),
                name="org_creator_affiliation_valid_window",
            ),
        )
        indexes = (
            models.Index(fields=("organization", "status")),
            models.Index(fields=("creator_profile", "status")),
        )
