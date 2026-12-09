from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models.base import UUIDTimeStampedModel
from apps.organizations.constants import BRANCH_STATUSES, BRANCH_TYPES
from apps.organizations.models.address import Address
from apps.organizations.models.base import ActorTrackingModel
from apps.organizations.validators.branch_validators import validate_operational_window

USER = settings.AUTH_USER_MODEL


class Branch(UUIDTimeStampedModel, ActorTrackingModel):
    institution = models.ForeignKey(
        "organizations.Institution", on_delete=models.PROTECT, related_name="branches"
    )
    branch_code = models.CharField(max_length=60)
    name = models.CharField(max_length=180)
    branch_type = models.CharField(
        max_length=50, choices=BRANCH_TYPES, default="campus", db_index=True
    )
    description = models.TextField(max_length=1500, blank=True)
    address = models.OneToOneField(
        Address, null=True, blank=True, on_delete=models.PROTECT, related_name="branch"
    )
    contact_reference = models.UUIDField(null=True, blank=True)
    timezone_override = models.CharField(max_length=80, blank=True)
    status = models.CharField(
        max_length=20, choices=BRANCH_STATUSES, default="draft", db_index=True
    )
    is_primary = models.BooleanField(default=False, db_index=True)
    operational_start_date = models.DateField(null=True, blank=True)
    operational_end_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ("institution", "name")
        constraints = (
            models.UniqueConstraint(
                fields=("institution", "branch_code"), name="branch_code_unique_per_institution"
            ),
            models.UniqueConstraint(
                fields=("institution",),
                condition=models.Q(is_primary=True, status="active"),
                name="one_active_primary_branch_per_institution",
            ),
            models.CheckConstraint(
                condition=models.Q(operational_end_date__isnull=True)
                | models.Q(operational_start_date__isnull=True)
                | models.Q(operational_end_date__gte=models.F("operational_start_date")),
                name="branch_operational_window_valid",
            ),
        )
        indexes = (
            models.Index(fields=("institution", "status")),
            models.Index(fields=("status", "is_primary")),
        )

    @property
    def tenant_scope_type(self):
        return "branch"

    @property
    def tenant_scope_id(self):
        return self.id

    def clean(self):
        validate_operational_window(self.operational_start_date, self.operational_end_date)
        if (
            self.institution_id
            and self.institution.operational_status in {"suspended", "deactivated", "closed"}
            and self.status == "active"
        ):
            raise ValidationError(
                "A branch cannot be active while its parent institution is not active."
            )

    def __str__(self):
        return f"{self.name} ({self.institution})"
