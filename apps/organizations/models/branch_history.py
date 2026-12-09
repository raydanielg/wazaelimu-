from django.conf import settings
from django.db import models

from apps.core.models.base import AppendOnlyUUIDModel


class BranchHistory(AppendOnlyUUIDModel):
    branch = models.ForeignKey(
        "organizations.Branch", on_delete=models.CASCADE, related_name="history"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="branch_history_actions",
    )
    action = models.CharField(max_length=80, db_index=True)
    previous_values = models.JSONField(default=dict, blank=True)
    new_values = models.JSONField(default=dict, blank=True)
    reason = models.TextField(max_length=1000, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = (models.Index(fields=("branch", "action", "created_at")),)
