from django.conf import settings
from django.db import models

from apps.core.models.base import UUIDTimeStampedModel
from apps.organizations.constants import (
    ACTIVE_APPLICATION_STATUSES,
    APPLICATION_STATUSES,
    INSTITUTION_TYPES,
)
from apps.organizations.models.base import application_reference
from apps.organizations.validators.organization_validators import validate_application_data

USER = settings.AUTH_USER_MODEL


def institution_application_reference():
    return application_reference("INA")


class InstitutionApplication(UUIDTimeStampedModel):
    application_reference = models.CharField(
        max_length=50, unique=True, default=institution_application_reference
    )
    applicant_user = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="institution_applications"
    )
    institution = models.ForeignKey(
        "organizations.Institution",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="applications",
    )
    proposed_organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.PROTECT,
        related_name="institution_applications",
    )
    proposed_legal_entity = models.ForeignKey(
        "organizations.LegalEntity",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="institution_applications",
    )
    proposed_institution_name = models.CharField(max_length=220)
    institution_type = models.CharField(max_length=80, choices=INSTITUTION_TYPES)
    country_code = models.CharField(max_length=2)
    location_reference = models.UUIDField(null=True, blank=True)
    application_data = models.JSONField(
        default=dict, blank=True, validators=(validate_application_data,)
    )
    status = models.CharField(
        max_length=30, choices=APPLICATION_STATUSES, default="draft", db_index=True
    )
    assigned_reviewer = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assigned_institution_applications",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    decision_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="decided_institution_applications",
    )
    decision_reason_code = models.CharField(max_length=80, blank=True)
    internal_notes = models.TextField(max_length=2000, blank=True)
    version = models.PositiveIntegerField(default=1)
    submitted_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = (
            models.UniqueConstraint(
                fields=("applicant_user", "proposed_organization", "proposed_institution_name"),
                condition=models.Q(status__in=ACTIVE_APPLICATION_STATUSES),
                name="institution_unique_active_application",
            ),
        )
        indexes = (
            models.Index(fields=("status", "submitted_at")),
            models.Index(fields=("proposed_organization", "status")),
            models.Index(fields=("applicant_user", "status")),
        )

    def clean(self):
        if (
            self.proposed_legal_entity
            and self.proposed_legal_entity.organization_id != self.proposed_organization_id
        ):
            from django.core.exceptions import ValidationError

            raise ValidationError(
                {"proposed_legal_entity": "Legal entity must belong to the selected organization."}
            )
