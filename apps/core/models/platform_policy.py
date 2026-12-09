from django.conf import settings
from django.db import models

from apps.core.constants import POLICY_TYPE_CHOICES

from .base import AppendOnlyUUIDModel, UUIDTimeStampedModel


class PlatformPolicy(UUIDTimeStampedModel):
    key = models.CharField(max_length=160, unique=True, db_index=True)
    name = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    policy_type = models.CharField(max_length=60, choices=POLICY_TYPE_CHOICES)
    configuration = models.JSONField(default=dict)
    version = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    effective_from = models.DateTimeField(null=True, blank=True)
    effective_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("key",)
        indexes = (models.Index(fields=("policy_type", "is_active")),)

    def __str__(self):
        return self.key


class PlatformPolicyRevision(AppendOnlyUUIDModel):
    policy = models.ForeignKey(PlatformPolicy, on_delete=models.CASCADE, related_name="revisions")
    version = models.PositiveIntegerField()
    previous_configuration = models.JSONField(default=dict)
    new_configuration = models.JSONField(default=dict)
    change_reason = models.TextField(blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    correlation_id = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = (
            models.UniqueConstraint(
                fields=("policy", "version"), name="core_policy_revision_unique_version"
            ),
        )
