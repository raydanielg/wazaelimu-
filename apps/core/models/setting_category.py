from django.core.exceptions import PermissionDenied
from django.db import models

from .base import UUIDTimeStampedModel


class SettingCategory(UUIDTimeStampedModel):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True, db_index=True)
    description = models.TextField(blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_system = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("display_order", "name")
        indexes = (models.Index(fields=("is_active", "display_order")),)
        constraints = (
            models.CheckConstraint(
                condition=models.Q(display_order__gte=0), name="core_category_display_order_gte_0"
            ),
        )

    def delete(self, *args, **kwargs):
        if self.is_system:
            raise PermissionDenied("Protected system categories cannot be deleted.")
        return super().delete(*args, **kwargs)

    def __str__(self):
        return self.name
