from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models.base import UUIDTimeStampedModel
from apps.organizations.constants import (
    LIVE_MEMBERSHIP_STATUSES,
    MEMBERSHIP_STATUSES,
    ORGANIZATION_MEMBERSHIP_TYPES,
    TRANSFER_STATUSES,
)
from apps.organizations.validators.membership_validators import validate_membership_window

USER = settings.AUTH_USER_MODEL


class OrganizationMembership(UUIDTimeStampedModel):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="memberships"
    )
    user = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="organization_memberships"
    )
    membership_type = models.CharField(
        max_length=50, choices=ORGANIZATION_MEMBERSHIP_TYPES, db_index=True
    )
    status = models.CharField(
        max_length=30, choices=MEMBERSHIP_STATUSES, default="pending_acceptance", db_index=True
    )
    invited_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="organization_invitations_sent",
    )
    joined_at = models.DateTimeField(null=True, blank=True)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_until = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="revoked_organization_memberships",
    )
    invitation_reference = models.UUIDField(null=True, blank=True)
    membership_reason = models.TextField(max_length=1000, blank=True)
    rbac_assignment_reference = models.UUIDField(null=True, blank=True)

    class Meta:
        ordering = ("organization", "user")
        constraints = (
            models.UniqueConstraint(
                fields=("organization", "user"),
                condition=models.Q(status__in=LIVE_MEMBERSHIP_STATUSES),
                name="org_unique_live_membership",
            ),
            models.CheckConstraint(
                condition=models.Q(valid_until__isnull=True)
                | models.Q(valid_until__gt=models.F("valid_from")),
                name="org_membership_valid_window",
            ),
        )
        indexes = (
            models.Index(fields=("organization", "status", "membership_type")),
            models.Index(fields=("user", "status")),
        )

    def clean(self):
        validate_membership_window(self.valid_from, self.valid_until)

    def __str__(self):
        return f"{self.user} in {self.organization}"


class OrganizationOwnershipTransfer(UUIDTimeStampedModel):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="ownership_transfers"
    )
    current_owner_membership = models.ForeignKey(
        OrganizationMembership, on_delete=models.PROTECT, related_name="outgoing_transfers"
    )
    target_membership = models.ForeignKey(
        OrganizationMembership, on_delete=models.PROTECT, related_name="incoming_transfers"
    )
    initiated_by = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="initiated_organization_ownership_transfers"
    )
    accepted_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="accepted_organization_ownership_transfers",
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
                fields=("organization",),
                condition=models.Q(status="pending_acceptance"),
                name="org_one_pending_ownership_transfer",
            ),
        )
        indexes = (models.Index(fields=("organization", "status", "expires_at")),)
