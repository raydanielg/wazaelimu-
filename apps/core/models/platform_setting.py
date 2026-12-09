from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import models

from apps.core.constants import CORE_PERMISSIONS, SETTING_DATA_TYPE_STRING, SETTING_DATA_TYPES

from .base import UUIDTimeStampedModel


class PlatformSetting(UUIDTimeStampedModel):
    category = models.ForeignKey(
        "core.SettingCategory", on_delete=models.PROTECT, related_name="settings"
    )
    key = models.CharField(max_length=180, unique=True, db_index=True)
    name = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    data_type = models.CharField(
        max_length=20, choices=SETTING_DATA_TYPES, default=SETTING_DATA_TYPE_STRING
    )
    default_value = models.JSONField(default=None, null=True, blank=True)
    current_value = models.JSONField(default=None, null=True, blank=True)
    validation_schema = models.JSONField(default=dict, blank=True)
    is_public = models.BooleanField(default=False)
    is_editable = models.BooleanField(default=True)
    is_required = models.BooleanField(default=False)
    is_sensitive = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    cache_ttl = models.PositiveIntegerField(default=300)
    version = models.PositiveIntegerField(default=1)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_core_settings",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_core_settings",
    )

    class Meta:
        ordering = ("key",)
        indexes = (
            models.Index(fields=("key", "is_active")),
            models.Index(fields=("category", "is_public")),
            models.Index(fields=("is_public", "is_sensitive")),
        )
        permissions = tuple(
            (permission, permission.replace("_", " ").title()) for permission in CORE_PERMISSIONS
        )

    def delete(self, *args, **kwargs):
        if self.is_required or not self.is_editable:
            raise PermissionDenied("Required or protected settings cannot be deleted.")
        return super().delete(*args, **kwargs)

    def __str__(self):
        return self.key
