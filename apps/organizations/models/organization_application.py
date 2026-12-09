from django.conf import settings
from django.db import models

from apps.core.models.base import UUIDTimeStampedModel
from apps.organizations.constants import (
    ACTIVE_APPLICATION_STATUSES,
    APPLICATION_STATUSES,
    ORGANIZATION_TYPES,
)
from apps.organizations.models.base import application_reference
from apps.organizations.validators.organization_validators import validate_application_data

USER = settings.AUTH_USER_MODEL


def organization_application_reference():
    return application_reference("OGA")


class OrganizationApplication(UUIDTimeStampedModel):
    application_reference = models.CharField(
        max_length=50, unique=True, default=organization_application_reference
    )
    applicant_user = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="organization_applications"
    )
    organization = models.ForeignKey(
        "organizations.Organization",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="applications",
    )
    proposed_name = models.CharField(max_length=220)
    proposed_type = models.CharField(max_length=80, choices=ORGANIZATION_TYPES)
    country_code = models.CharField(max_length=2)
    description = models.TextField(max_length=2500, blank=True)
    website_url = models.URLField(max_length=500, blank=True)
    initial_contact_reference = models.UUIDField(null=True, blank=True)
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
        related_name="assigned_organization_applications",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    decision_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="decided_organization_applications",
    )
    decision_at = models.DateTimeField(null=True, blank=True)
    decision_reason_code = models.CharField(max_length=80, blank=True)
    decision_notes = models.TextField(max_length=2000, blank=True)
    application_version = models.PositiveIntegerField(default=1)
    submitted_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = (
            models.UniqueConstraint(
                fields=("applicant_user", "proposed_name"),
                condition=models.Q(status__in=ACTIVE_APPLICATION_STATUSES),
                name="org_unique_active_application_per_name",
            ),
        )
        indexes = (
            models.Index(fields=("status", "submitted_at")),
            models.Index(fields=("applicant_user", "status")),
            models.Index(fields=("assigned_reviewer", "status")),
        )

    def __str__(self):
        return f"{self.application_reference} ({self.proposed_name})"
