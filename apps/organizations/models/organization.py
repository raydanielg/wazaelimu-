from django.conf import settings
from django.db import models

from apps.core.models.base import UUIDTimeStampedModel
from apps.organizations.constants import (
    APPLICATION_STATUSES,
    ORGANIZATION_OPERATIONAL_STATUSES,
    ORGANIZATION_TYPES,
    PUBLIC_VISIBILITY,
    VERIFICATION_STATUSES,
)
from apps.organizations.models.address import Address
from apps.organizations.models.base import ActorTrackingModel, business_code
from apps.organizations.validators.organization_validators import (
    validate_organization_type,
    validate_public_slug,
)

USER = settings.AUTH_USER_MODEL


def organization_code():
    return business_code("ORG")


class Organization(UUIDTimeStampedModel, ActorTrackingModel):
    organization_code = models.CharField(max_length=32, unique=True, default=organization_code)
    slug = models.SlugField(
        max_length=140, unique=True, null=True, blank=True, validators=(validate_public_slug,)
    )
    legal_name_reference = models.UUIDField(null=True, blank=True)
    display_name = models.CharField(max_length=220, db_index=True)
    organization_type = models.CharField(
        max_length=80,
        choices=ORGANIZATION_TYPES,
        validators=(validate_organization_type,),
        db_index=True,
    )
    description = models.TextField(max_length=2500, blank=True)
    website_url = models.URLField(max_length=500, blank=True)
    country_code = models.CharField(max_length=2, db_index=True)
    primary_address = models.OneToOneField(
        Address, null=True, blank=True, on_delete=models.PROTECT, related_name="organization"
    )
    logo_asset_reference = models.UUIDField(null=True, blank=True)
    operational_status = models.CharField(
        max_length=30, choices=ORGANIZATION_OPERATIONAL_STATUSES, default="draft", db_index=True
    )
    verification_status = models.CharField(
        max_length=30, choices=VERIFICATION_STATUSES, default="not_started", db_index=True
    )
    application_status = models.CharField(
        max_length=30, choices=APPLICATION_STATUSES, default="draft", db_index=True
    )
    public_visibility = models.CharField(
        max_length=20, choices=PUBLIC_VISIBILITY, default="hidden", db_index=True
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.PROTECT, related_name="approved_organizations"
    )
    activated_at = models.DateTimeField(null=True, blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)
    suspended_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="suspended_organizations",
    )
    suspension_reason_code = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ("display_name",)
        indexes = (
            models.Index(fields=("operational_status", "verification_status")),
            models.Index(fields=("country_code", "organization_type")),
            models.Index(fields=("public_visibility", "operational_status")),
        )

    @property
    def tenant_scope_type(self):
        return "organization"

    @property
    def tenant_scope_id(self):
        return self.id

    def __str__(self):
        return self.display_name
