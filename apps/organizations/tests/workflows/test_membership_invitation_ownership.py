import pytest

from apps.organizations.exceptions import OrganizationConflictError
from apps.organizations.services.organization_invitation_service import (
    OrganizationInvitationService,
)
from apps.organizations.services.organization_membership_service import (
    OrganizationMembershipService,
)


@pytest.mark.django_db
def test_invitation_acceptance_creates_membership_and_token_cannot_be_reused(
    applicant, other_user, approved_organization, privileged_context
):
    invitation_service = OrganizationInvitationService()
    invitation, raw_token, delivery = invitation_service.create(
        applicant,
        approved_organization,
        {"invited_user_id": str(other_user.id), "membership_type": "staff"},
        context=privileged_context,
    )
    assert invitation.status == "pending"
    assert delivery["queued"] is True
    from apps.identity.services.utils import decrypt_value
    from apps.notifications.models import NotificationMessage

    msg = NotificationMessage.objects.get(
        recipient_user=other_user, event_code="organization.membership.invited"
    )
    assert raw_token not in str(msg.safe_context)
    email_attempt = msg.delivery_attempts.get(channel="email")
    assert raw_token in decrypt_value(email_attempt.payload_ciphertext)
    membership = invitation_service.accept(other_user, raw_token)
    assert membership.status == "active"
    assert membership.membership_type == "staff"
    with pytest.raises(OrganizationConflictError):
        invitation_service.accept(other_user, raw_token)


@pytest.mark.django_db
def test_ownership_transfer_requires_active_member_and_preserves_owner_invariant(
    applicant, other_user, approved_organization, privileged_context
):
    membership_service = OrganizationMembershipService()
    target = membership_service.create_membership(
        approved_organization, other_user, "staff", invited_by=applicant, reason="test target"
    )
    transfer, raw_token = membership_service.initiate_ownership_transfer(
        applicant, approved_organization, target, context=privileged_context
    )
    assert transfer.status == "pending_acceptance"
    transfer = membership_service.accept_ownership_transfer(other_user, raw_token)
    assert transfer.status == "accepted"
    target.refresh_from_db()
    old_owner = approved_organization.memberships.get(user=applicant)
    assert target.membership_type == "owner"
    assert old_owner.membership_type == "organization_admin"
    with pytest.raises(OrganizationConflictError):
        membership_service.revoke(applicant, target, context=privileged_context)


@pytest.mark.django_db
def test_membership_suspend_reinstate_and_type_change_reconcile_rbac(
    applicant, other_user, approved_organization, privileged_context
):
    service = OrganizationMembershipService()
    membership = service.create_membership(
        approved_organization, other_user, "staff", invited_by=applicant, reason="test"
    )
    membership = service.change_type(
        applicant, membership, "contributor", context=privileged_context
    )
    assert membership.membership_type == "contributor"
    membership = service.suspend(applicant, membership, context=privileged_context)
    assert membership.status == "suspended"
    membership = service.reinstate(applicant, membership, context=privileged_context)
    assert membership.status == "active"
