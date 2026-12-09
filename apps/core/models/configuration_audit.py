from django.conf import settings
from django.db import models

from .base import AppendOnlyUUIDModel


class ConfigurationAuditEvent(AppendOnlyUUIDModel):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    action = models.CharField(max_length=120, db_index=True)
    object_type = models.CharField(max_length=120, db_index=True)
    object_id = models.CharField(max_length=100)
    safe_metadata = models.JSONField(default=dict, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    source_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = (
            models.Index(fields=("object_type", "object_id")),
            models.Index(fields=("actor", "action")),
        )

    def __str__(self):
        return f"{self.action} {self.object_type}:{self.object_id}"
