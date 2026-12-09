import pytest

from apps.creators.models import CreatorProfile, PublisherProfile
from apps.organizations.services.legal_entity_service import LegalEntityService
from apps.organizations.services.relationship_service import RelationshipService
from apps.organizations.services.verification_service import VerificationService


@pytest.mark.django_db
def test_organization_verification_evidence_and_case_completion(
    applicant, admin, privileged_context, approved_organization
):
    case = approved_organization.verification_cases.get()
    service = VerificationService()
    evidence = service.submit_evidence(
        applicant,
        case,
        {"evidence_type": "organizational_identity", "evidence_reference": "registry-cert-001"},
        context=privileged_context,
    )
    assert evidence.verification_status == "pending"
    case.refresh_from_db()
    assert case.status == "in_review"
    evidence = service.review_evidence(admin, evidence, "verified", context=privileged_context)
    assert evidence.verification_status == "verified"
    case = service.complete_case(admin, case, "verified", context=privileged_context)
    assert case.status == "verified"
    approved_organization.refresh_from_db()
    assert approved_organization.verification_status == "verified"


@pytest.mark.django_db
def test_legal_entity_verification_evidence_model_resolution(
    applicant, admin, privileged_context, approved_organization
):
    entity = LegalEntityService().create(
        applicant,
        approved_organization,
        {
            "legal_name": "Verification Legal Ltd",
            "legal_form": "registered_company",
            "registration_country_code": "tz",
        },
        context=privileged_context,
    )
    entity = LegalEntityService().submit_verification(applicant, entity, context=privileged_context)
    case = entity.verification_cases.latest("created_at")
    evidence = VerificationService().submit_evidence(
        applicant,
        case,
        {"evidence_type": "legal_identity", "evidence_reference": "legal-cert-001"},
        context=privileged_context,
    )
    assert evidence.verification_case_id == case.id


@pytest.mark.django_db
def test_publisher_creator_relationships_reference_module05_profiles(
    applicant, other_user, approved_organization, privileged_context
):
    publisher = PublisherProfile.objects.create(
        legal_business_name="Publisher Ltd",
        public_publisher_name="Publisher",
        operational_status="active",
        application_status="approved",
    )
    creator = CreatorProfile.objects.create(
        user=other_user,
        public_creator_name="Creator",
        operational_status="active",
        application_status="approved",
    )
    service = RelationshipService()
    link = service.link_publisher(
        applicant,
        approved_organization,
        publisher.id,
        "publishing_partner",
        context=privileged_context,
    )
    affiliation = service.affiliate_creator(
        applicant,
        approved_organization,
        creator.id,
        "educational_partner",
        context=privileged_context,
    )
    assert link.publisher_profile == publisher
    assert affiliation.creator_profile == creator
    link = service.revoke_publisher_link(applicant, link, context=privileged_context)
    affiliation = service.revoke_creator_affiliation(
        applicant, affiliation, context=privileged_context
    )
    assert link.status == "revoked"
    assert affiliation.status == "revoked"
