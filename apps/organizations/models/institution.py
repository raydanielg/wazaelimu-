from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models.base import UUIDTimeStampedModel
from apps.organizations.constants import (
    APPLICATION_STATUSES,
    INSTITUTION_OPERATIONAL_STATUSES,
    INSTITUTION_TYPES,
    PUBLIC_VISIBILITY,
    VERIFICATION_STATUSES,
)
from apps.organizations.models.address import Address
from apps.organizations.models.base import ActorTrackingModel, business_code
from apps.organizations.validators.institution_validators import validate_institution_type

USER = settings.AUTH_USER_MODEL


def institution_code():
    return business_code("INS")


class Institution(UUIDTimeStampedModel, ActorTrackingModel):
    institution_code = models.CharField(max_length=32, unique=True, default=institution_code)
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="institutions"
    )
    legal_entity = models.ForeignKey(
        "organizations.LegalEntity",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="institutions",
    )
    name = models.CharField(max_length=220, db_index=True)
    public_name = models.CharField(max_length=220, blank=True)
    institution_type = models.CharField(
        max_length=80,
        choices=INSTITUTION_TYPES,
        validators=(validate_institution_type,),
        db_index=True,
    )
    description = models.TextField(max_length=2500, blank=True)
    education_level_reference = models.UUIDField(null=True, blank=True)
    curriculum_reference = models.UUIDField(null=True, blank=True)
    country_code = models.CharField(max_length=2, db_index=True)
    primary_address = models.OneToOneField(
        Address, null=True, blank=True, on_delete=models.PROTECT, related_name="institution"
    )
    official_website = models.URLField(max_length=500, blank=True)
    public_contact_reference = models.UUIDField(null=True, blank=True)
    logo_asset_reference = models.UUIDField(null=True, blank=True)
    verification_status = models.CharField(
        max_length=30, choices=VERIFICATION_STATUSES, default="not_started", db_index=True
    )
    application_status = models.CharField(
        max_length=30, choices=APPLICATION_STATUSES, default="draft", db_index=True
    )
    operational_status = models.CharField(
        max_length=30, choices=INSTITUTION_OPERATIONAL_STATUSES, default="draft", db_index=True
    )
    public_visibility = models.CharField(
        max_length=20, choices=PUBLIC_VISIBILITY, default="hidden", db_index=True
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.PROTECT, related_name="approved_institutions"
    )
    activated_at = models.DateTimeField(null=True, blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)
    suspended_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.PROTECT, related_name="suspended_institutions"
    )
    suspension_reason_code = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ("name",)
        constraints = (
            models.UniqueConstraint(
                fields=("organization", "name"), name="institution_name_unique_per_organization"
            ),
        )
        indexes = (
            models.Index(fields=("organization", "operational_status")),
            models.Index(fields=("legal_entity", "operational_status")),
            models.Index(fields=("country_code", "institution_type")),
            models.Index(fields=("public_visibility", "operational_status")),
        )

    @property
    def tenant_scope_type(self):
        return "institution"

    @property
    def tenant_scope_id(self):
        return self.id

    def clean(self):
        if self.legal_entity and self.legal_entity.organization_id != self.organization_id:
            raise ValidationError(
                {"legal_entity": "Legal entity must belong to the institution organization."}
            )

    def __str__(self):
        return self.public_name or self.name
