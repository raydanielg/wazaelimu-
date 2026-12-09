from django.db import models

from apps.core.constants import (
    MODULE_GROUPS,
    MODULE_INITIALIZATION_STATUSES,
    MODULE_INSTALLATION_RESERVED,
    MODULE_INSTALLATION_STATUSES,
    MODULE_OPERATIONAL_NOT_INSTALLED,
    MODULE_OPERATIONAL_STATUSES,
)

from .base import UUIDTimeStampedModel


class ModuleRegistry(UUIDTimeStampedModel):
    code = models.SlugField(max_length=100, unique=True, db_index=True)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    version = models.CharField(max_length=40, default="0.1.0")
    group = models.CharField(max_length=40, choices=MODULE_GROUPS)
    app_label = models.CharField(max_length=100)
    installation_status = models.CharField(
        max_length=30, choices=MODULE_INSTALLATION_STATUSES, default=MODULE_INSTALLATION_RESERVED
    )
    operational_status = models.CharField(
        max_length=30, choices=MODULE_OPERATIONAL_STATUSES, default=MODULE_OPERATIONAL_NOT_INSTALLED
    )
    is_enabled = models.BooleanField(default=False)
    is_critical = models.BooleanField(default=False)
    initialization_status = models.CharField(
        max_length=30, choices=MODULE_INITIALIZATION_STATUSES, default="pending"
    )
    display_order = models.PositiveIntegerField(default=0)
    api_namespace = models.CharField(max_length=120, blank=True)
    documentation_reference = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("display_order", "code")
        indexes = (
            models.Index(fields=("group", "is_enabled")),
            models.Index(fields=("installation_status", "operational_status")),
        )

    def __str__(self):
        return self.code


class ModuleDependency(UUIDTimeStampedModel):
    module = models.ForeignKey(
        ModuleRegistry, on_delete=models.CASCADE, related_name="dependencies"
    )
    depends_on = models.ForeignKey(
        ModuleRegistry, on_delete=models.PROTECT, related_name="dependents"
    )

    class Meta:
        ordering = ("module", "depends_on")
        constraints = (
            models.UniqueConstraint(
                fields=("module", "depends_on"), name="core_module_dependency_unique"
            ),
            models.CheckConstraint(
                condition=~models.Q(module=models.F("depends_on")),
                name="core_module_dependency_no_self",
            ),
        )

    def __str__(self):
        return f"{self.module.code} depends on {self.depends_on.code}"
