from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models.base import UUIDTimeStampedModel
from apps.organizations.constants import (
    INSTITUTION_MEMBERSHIP_TYPES,
    LIVE_MEMBERSHIP_STATUSES,
    MEMBERSHIP_STATUSES,
    TRANSFER_STATUSES,
)
from apps.organizations.validators.membership_validators import validate_membership_window

USER = settings.AUTH_USER_MODEL


class InstitutionMembership(UUIDTimeStampedModel):
    institution = models.ForeignKey(
        "organizations.Institution", on_delete=models.PROTECT, related_name="memberships"
    )
    user = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="institution_memberships")
    membership_type = models.CharField(
        max_length=60, choices=INSTITUTION_MEMBERSHIP_TYPES, db_index=True
    )
    status = models.CharField(
        max_length=30, choices=MEMBERSHIP_STATUSES, default="pending_acceptance", db_index=True
    )
    invited_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="institution_invitations_sent",
    )
    accepted_at = models.DateTimeField(null=True, blank=True)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_until = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="revoked_institution_memberships",
    )
    rbac_assignment_reference = models.UUIDField(null=True, blank=True)

    class Meta:
        ordering = ("institution", "user")
        constraints = (
            models.UniqueConstraint(
                fields=("institution", "user"),
                condition=models.Q(status__in=LIVE_MEMBERSHIP_STATUSES),
                name="institution_unique_live_membership",
            ),
            models.CheckConstraint(
                condition=models.Q(valid_until__isnull=True)
                | models.Q(valid_until__gt=models.F("valid_from")),
                name="institution_membership_valid_window",
            ),
        )
        indexes = (
            models.Index(fields=("institution", "status", "membership_type")),
            models.Index(fields=("user", "status")),
        )

    def clean(self):
        validate_membership_window(self.valid_from, self.valid_until)


class InstitutionOwnershipTransfer(UUIDTimeStampedModel):
    institution = models.ForeignKey(
        "organizations.Institution", on_delete=models.PROTECT, related_name="ownership_transfers"
    )
    current_owner_membership = models.ForeignKey(
        InstitutionMembership, on_delete=models.PROTECT, related_name="outgoing_transfers"
    )
    target_membership = models.ForeignKey(
        InstitutionMembership, on_delete=models.PROTECT, related_name="incoming_transfers"
    )
    initiated_by = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="initiated_institution_ownership_transfers"
    )
    accepted_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="accepted_institution_ownership_transfers",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    status = models.CharField(
        max_length=30, choices=TRANSFER_STATUSES, default="pending_acceptance", db_index=True
    )
    expires_at = models.DateTimeField(db_index=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    reason = models.TextField(max_length=1000, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("institution",),
                condition=models.Q(status="pending_acceptance"),
                name="institution_one_pending_ownership_transfer",
            ),
        )
        indexes = (models.Index(fields=("institution", "status", "expires_at")),)
