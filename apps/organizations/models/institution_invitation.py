from django.conf import settings
from django.db import models

from apps.core.models.base import UUIDTimeStampedModel
from apps.organizations.constants import INSTITUTION_MEMBERSHIP_TYPES, INVITATION_STATUSES

USER = settings.AUTH_USER_MODEL


class InstitutionInvitation(UUIDTimeStampedModel):
    institution = models.ForeignKey(
        "organizations.Institution", on_delete=models.PROTECT, related_name="invitations"
    )
    invited_user = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="institution_invitations",
    )
    destination_reference_hash = models.CharField(max_length=64, blank=True, db_index=True)
    invitation_token_hash = models.CharField(max_length=64, unique=True)
    invited_by = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="issued_institution_invitations"
    )
    proposed_membership_type = models.CharField(max_length=60, choices=INSTITUTION_MEMBERSHIP_TYPES)
    proposed_scope = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=20, choices=INVITATION_STATUSES, default="pending", db_index=True
    )
    expires_at = models.DateTimeField(db_index=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = (
            models.Index(fields=("institution", "status", "expires_at")),
            models.Index(fields=("invited_user", "status")),
        )
