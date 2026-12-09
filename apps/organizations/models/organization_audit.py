from django.conf import settings
from django.db import models

from apps.core.models.base import AppendOnlyUUIDModel


class OrganizationAuditEvent(AppendOnlyUUIDModel):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="organization_audit_actions",
    )
    subject_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="organization_audit_subjects",
    )
    organization = models.ForeignKey(
        "organizations.Organization",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    institution = models.ForeignKey(
        "organizations.Institution",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    branch = models.ForeignKey(
        "organizations.Branch",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    object_type = models.CharField(max_length=100, db_index=True)
    object_id = models.UUIDField(null=True, blank=True, db_index=True)
    action = models.CharField(max_length=120, db_index=True)
    previous_state = models.JSONField(default=dict, blank=True)
    new_state = models.JSONField(default=dict, blank=True)
    reason_code = models.CharField(max_length=80, blank=True)
    reason = models.TextField(max_length=1000, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = (
            models.Index(fields=("organization", "action", "created_at")),
            models.Index(fields=("institution", "action", "created_at")),
            models.Index(fields=("object_type", "object_id", "created_at")),
        )
