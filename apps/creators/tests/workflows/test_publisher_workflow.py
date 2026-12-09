import pytest

from apps.access_control.models import UserRoleAssignment
from apps.access_control.services.authorization_service import AuthorizationService
from apps.creators.exceptions import CreatorConflictError, CreatorPermissionDenied
from apps.creators.models import PublisherMembership
from apps.creators.services.agreement_service import PublisherAgreementService
from apps.creators.services.publisher_service import (
    PublisherMembershipService,
    PublisherOnboardingService,
    PublisherReviewService,
    PublisherVerificationService,
)
from apps.creators.tests.conftest import publisher_agreement


def complete_publisher(applicant, reviewer, privileged_context):
    onboarding = PublisherOnboardingService()
    app = onboarding.create_application(applicant, {
        "proposed_publisher_name": "Elimu Books", "proposed_legal_business_name": "Elimu Books Ltd",
        "publisher_type": "educational_publisher", "business_description": "Educational publisher",
    })
    onboarding.submit(applicant, app)
    app.refresh_from_db()
    case = app.verification_cases.get()
    verification = PublisherVerificationService()
    evidence = verification.submit_evidence(applicant, case, {"evidence_type": "business_registration", "evidence_reference": "BRELA-CONTROLLED-001"})
    verification.review_evidence(reviewer, evidence, True, context=privileged_context)
    verification.decide_case(reviewer, case, True, context=privileged_context)
    agreement = publisher_agreement()
    PublisherAgreementService().accept_publisher(applicant, app.publisher_profile, agreement, explicit_acceptance=True)
    approved = PublisherReviewService().approve(reviewer, app, context=privileged_context)
    return approved


@pytest.mark.django_db
def test_publisher_approval_creates_scoped_owner_and_allows_member_invitation(applicant, reviewer, other_user, privileged_context):
    approved = complete_publisher(applicant, reviewer, privileged_context)
    publisher = approved.publisher_profile
    owner_membership = PublisherMembership.objects.get(publisher=publisher, user=applicant)
    assert owner_membership.membership_type == "owner"
    assert owner_membership.status == "active"
    assert UserRoleAssignment.objects.filter(id=owner_membership.rbac_assignment_reference, scope_type="publisher", scope_id=publisher.id, status="active").exists()
    invitation = PublisherMembershipService().invite(applicant, publisher, other_user, "manager", context=privileged_context)
    accepted = PublisherMembershipService().accept(other_user, invitation)
    assert accepted.status == "active"
    assert AuthorizationService().has_scoped_permission(other_user, "publishers.members.invite", {"type": "publisher", "id": str(publisher.id)}, privileged_context)


@pytest.mark.django_db
def test_member_cannot_invite_themselves(applicant, reviewer, privileged_context):
    approved = complete_publisher(applicant, reviewer, privileged_context)
    with pytest.raises(CreatorPermissionDenied):
        PublisherMembershipService().invite(applicant, approved.publisher_profile, applicant, "manager", context=privileged_context)


@pytest.mark.django_db
def test_last_owner_cannot_be_revoked(applicant, reviewer, privileged_context):
    approved = complete_publisher(applicant, reviewer, privileged_context)
    membership = PublisherMembership.objects.get(publisher=approved.publisher_profile, user=applicant)
    with pytest.raises(CreatorConflictError):
        PublisherMembershipService().revoke(applicant, membership, context=privileged_context)
