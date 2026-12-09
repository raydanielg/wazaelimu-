from django.conf import settings
from django.db import models

from .base import AppendOnlyUUIDModel


class SettingRevision(AppendOnlyUUIDModel):
    setting = models.ForeignKey(
        "core.PlatformSetting", on_delete=models.CASCADE, related_name="revisions"
    )
    version = models.PositiveIntegerField()
    previous_value = models.JSONField(null=True, blank=True)
    new_value = models.JSONField(null=True, blank=True)
    change_reason = models.TextField(blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="core_setting_revisions",
    )
    source = models.CharField(max_length=80, default="api")
    correlation_id = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = (
            models.UniqueConstraint(
                fields=("setting", "version"), name="core_setting_revision_unique_version"
            ),
        )
        indexes = (models.Index(fields=("setting", "-created_at")),)

    def __str__(self):
        return f"{self.setting.key} v{self.version}"
