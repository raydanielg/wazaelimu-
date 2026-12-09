from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.constants import MAINTENANCE_STATUS_CHOICES, MAINTENANCE_TYPE_CHOICES

from .base import UUIDTimeStampedModel


class MaintenanceWindow(UUIDTimeStampedModel):
    title = models.CharField(max_length=180)
    reason = models.CharField(max_length=255)
    internal_description = models.TextField(blank=True)
    public_message = models.TextField(default="Waza Elimu is temporarily unavailable.")
    maintenance_type = models.CharField(
        max_length=30, choices=MAINTENANCE_TYPE_CHOICES, default="scheduled"
    )
    affected_scopes = models.JSONField(default=list, blank=True)
    allowed_route_prefixes = models.JSONField(default=list, blank=True)
    starts_at = models.DateTimeField()
    expected_ends_at = models.DateTimeField(null=True, blank=True)
    actual_ended_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=30, choices=MAINTENANCE_STATUS_CHOICES, default="scheduled", db_index=True
    )
    is_emergency = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_maintenance_windows",
    )
    activated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="activated_maintenance_windows",
    )
    deactivated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deactivated_maintenance_windows",
    )

    class Meta:
        ordering = ("-starts_at",)
        indexes = (
            models.Index(fields=("status", "starts_at")),
            models.Index(fields=("starts_at", "expected_ends_at")),
        )

    def clean(self):
        if self.expected_ends_at and self.expected_ends_at <= self.starts_at:
            raise ValidationError(
                {"expected_ends_at": "Expected completion must be after the start time."}
            )

    def __str__(self):
        return self.title
