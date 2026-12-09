from django.core.exceptions import ValidationError
from django.db import models

from apps.core.constants import ENVIRONMENT_ALL, ENVIRONMENT_CHOICES

from .base import UUIDTimeStampedModel


class FeatureFlag(UUIDTimeStampedModel):
    name = models.CharField(max_length=160)
    key = models.CharField(max_length=160, unique=True, db_index=True)
    description = models.TextField(blank=True)
    is_enabled = models.BooleanField(default=False)
    environment = models.CharField(
        max_length=20, choices=ENVIRONMENT_CHOICES, default=ENVIRONMENT_ALL
    )
    rollout_percentage = models.PositiveSmallIntegerField(default=0)
    targeting_rules = models.JSONField(default=dict, blank=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    default_value = models.BooleanField(default=False)
    is_public = models.BooleanField(default=False)

    class Meta:
        ordering = ("key",)
        indexes = (
            models.Index(fields=("key", "is_enabled")),
            models.Index(fields=("environment", "is_enabled")),
        )
        constraints = (
            models.CheckConstraint(
                condition=models.Q(rollout_percentage__gte=0, rollout_percentage__lte=100),
                name="core_feature_flag_rollout_0_100",
            ),
        )

    def clean(self):
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "End time must be after start time."})

    def __str__(self):
        return self.key
