from django.conf import settings
from django.db import models

from apps.core.models.base import AppendOnlyUUIDModel


class OrganizationStatusHistory(AppendOnlyUUIDModel):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="status_history"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="organization_status_actions",
    )
    previous_status = models.CharField(max_length=40, blank=True)
    new_status = models.CharField(max_length=40)
    reason_code = models.CharField(max_length=80, blank=True)
    reason = models.TextField(max_length=1000, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = (models.Index(fields=("organization", "new_status", "created_at")),)
