import pytest

from apps.access_control.models import Role, UserRoleAssignment
from apps.creators.exceptions import (
    CreatorConflictError,
    CreatorPermissionDenied,
    CreatorValidationError,
)
from apps.creators.models import CreatorVerificationCase
from apps.creators.services.agreement_service import CreatorAgreementService
from apps.creators.services.creator_service import (
    CreatorOnboardingService,
    CreatorReviewService,
    CreatorVerificationService,
)
from apps.creators.tests.conftest import creator_agreement


def complete_creator_application(applicant, reviewer, privileged_context):
    onboarding = CreatorOnboardingService()
    app = onboarding.create_application(applicant, {
        "creator_type": "teacher", "proposed_public_name": "Mwalimu Example",
        "professional_title": "Science Teacher", "biography": "Experienced science educator",
    })
    onboarding.submit(applicant, app)
    app.refresh_from_db()
    case = app.verification_cases.get()
    verification = CreatorVerificationService()
    evidence = verification.submit_evidence(applicant, case, {"evidence_type": "identity", "evidence_reference": "EVIDENCE-001"})
    verification.review_evidence(reviewer, evidence, True, context=privileged_context)
    verification.decide_case(reviewer, case, True, context=privileged_context)
    agreement = creator_agreement()
    CreatorAgreementService().accept_creator(applicant, app.creator_profile, agreement, explicit_acceptance=True)
    return app


@pytest.mark.django_db
def test_creator_full_approval_activates_profile_and_system_role(applicant, reviewer, privileged_context):
    app = complete_creator_application(applicant, reviewer, privileged_context)
    approved = CreatorReviewService().approve(reviewer, app, context=privileged_context)
    assert approved.status == "approved"
    profile = approved.creator_profile
    profile.refresh_from_db()
    assert profile.operational_status == "active"
    role = Role.objects.get(code="creator")
    assert UserRoleAssignment.objects.filter(user=applicant, role=role, status="active", scope_type="global").exists()


@pytest.mark.django_db
def test_applicant_cannot_approve_own_application(applicant, reviewer, privileged_context):
    app = complete_creator_application(applicant, reviewer, privileged_context)
    with pytest.raises(CreatorPermissionDenied):
        CreatorReviewService().approve(applicant, app, context=privileged_context)


@pytest.mark.django_db
def test_unconfigured_creator_verification_policy_fails_closed(applicant, reviewer, privileged_context):
    from apps.core.models import PlatformPolicy
    PlatformPolicy.objects.filter(key="creators.verification_requirements").update(configuration={"verification_required": True, "required_evidence_types": []})
    onboarding = CreatorOnboardingService()
    app = onboarding.create_application(applicant, {"creator_type": "teacher", "proposed_public_name": "Safe Name"})
    onboarding.submit(applicant, app)
    case = CreatorVerificationCase.objects.get(application=app)
    with pytest.raises(CreatorValidationError):
        CreatorVerificationService().decide_case(reviewer, case, True, context=privileged_context)


@pytest.mark.django_db
def test_second_active_creator_application_is_rejected(applicant):
    service = CreatorOnboardingService()
    service.create_application(applicant, {"creator_type": "teacher", "proposed_public_name": "Name One"})
    with pytest.raises(CreatorConflictError):
        service.create_application(applicant, {"creator_type": "author", "proposed_public_name": "Name Two"})
