import pytest
from django.core.cache import cache

from apps.access_control.models import UserRoleAssignment
from apps.organizations.exceptions import OrganizationConflictError, OrganizationPermissionDenied
from apps.organizations.services.branch_service import BranchService
from apps.organizations.services.institution_application_service import (
    InstitutionApplicationService,
)
from apps.organizations.services.legal_entity_service import LegalEntityService
from apps.organizations.services.organization_application_service import (
    OrganizationApplicationService,
)


@pytest.mark.django_db
def test_organization_application_submit_approve_creates_owner_and_scoped_rbac(
    applicant, admin, privileged_context
):
    service = OrganizationApplicationService()
    app = service.create(
        applicant,
        {
            "proposed_name": "Workflow Org",
            "proposed_type": "education_group",
            "country_code": "tz",
            "status": "approved",
            "decision_reason_code": "forged",
        },
    )
    assert app.status == "draft"
    assert not hasattr(app, "forged")
    app = service.submit(applicant, app)
    assert app.status == "submitted"
    assert service.submit(applicant, app).status == "submitted"
    app = service.approve(admin, app, context=privileged_context)
    cache.clear()
    organization = app.organization
    assert organization.operational_status == "active"
    membership = organization.memberships.get(user=applicant)
    assert membership.membership_type == "owner"
    assert UserRoleAssignment.objects.filter(
        user=applicant,
        role__code="organization_owner",
        scope_type="organization",
        scope_id=organization.id,
        status="active",
    ).exists()
    assert organization.verification_cases.filter(
        verification_type="organizational_identity"
    ).exists()


@pytest.mark.django_db
def test_duplicate_active_application_and_applicant_self_approval_blocked(
    applicant, admin, privileged_context
):
    service = OrganizationApplicationService()
    first = service.create(
        applicant,
        {
            "proposed_name": "Duplicate Org",
            "proposed_type": "education_group",
            "country_code": "tz",
        },
    )
    with pytest.raises(OrganizationConflictError):
        service.create(
            applicant,
            {
                "proposed_name": "Duplicate Org",
                "proposed_type": "education_group",
                "country_code": "tz",
            },
        )
    first = service.submit(applicant, first)
    with pytest.raises(OrganizationPermissionDenied):
        service.approve(applicant, first, context=privileged_context)


@pytest.mark.django_db
def test_institution_approval_hierarchy_and_branch_rules(
    applicant, admin, privileged_context, approved_organization
):
    service = InstitutionApplicationService()
    app = service.create(
        applicant,
        approved_organization,
        {
            "proposed_institution_name": "Workflow School",
            "institution_type": "primary_school",
        },
    )
    app = service.submit(applicant, app)
    app = service.approve(admin, app, context=privileged_context)
    cache.clear()
    institution = app.institution
    assert institution.organization == approved_organization
    assert institution.operational_status == "active"
    assert UserRoleAssignment.objects.filter(
        user=applicant,
        role__code="institution_owner",
        scope_type="institution",
        scope_id=institution.id,
        status="active",
    ).exists()
    branch_service = BranchService()
    first = branch_service.create(
        applicant, institution, {"name": "Main", "branch_code": "MAIN", "is_primary": True}
    )
    second = branch_service.create(
        applicant, institution, {"name": "North", "branch_code": "NORTH", "is_primary": True}
    )
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.is_primary is False
    assert second.is_primary is True
    with pytest.raises(OrganizationConflictError):
        branch_service.create(applicant, institution, {"name": "Duplicate", "branch_code": "MAIN"})


@pytest.mark.django_db
def test_cross_organization_institution_application_denied(
    applicant, other_user, approved_organization
):
    with pytest.raises(OrganizationPermissionDenied):
        InstitutionApplicationService().create(
            other_user,
            approved_organization,
            {
                "proposed_institution_name": "Intruder School",
                "institution_type": "primary_school",
            },
        )


@pytest.mark.django_db
def test_legal_entity_sensitive_values_encrypted_and_material_change_resets_verification(
    applicant, admin, privileged_context, approved_organization
):
    service = LegalEntityService()
    entity = service.create(
        applicant,
        approved_organization,
        {
            "legal_name": "Workflow Legal Ltd",
            "legal_form": "registered_company",
            "registration_country_code": "tz",
            "registration_number": "REG-123",
            "tax_reference": "TIN-123",
        },
        context=privileged_context,
    )
    assert entity.registration_number != "REG-123"
    assert entity.get_registration_number() == "REG-123"
    entity = service.mark_verified(admin, entity, context=privileged_context)
    assert entity.verification_status == "verified"
    entity = service.update(
        applicant, entity, {"registration_number": "REG-456"}, context=privileged_context
    )
    assert entity.verification_status == "pending"
    assert entity.get_registration_number() == "REG-456"


@pytest.mark.django_db
def test_changes_requested_applications_must_be_resubmitted_before_approval(
    applicant, admin, privileged_context, approved_organization
):
    organization_service = OrganizationApplicationService()
    organization_application = organization_service.create(
        applicant,
        {
            "proposed_name": "Resubmission Org",
            "proposed_type": "education_group",
            "country_code": "tz",
        },
    )
    organization_application = organization_service.submit(applicant, organization_application)
    organization_application = organization_service.request_changes(
        admin, organization_application, reason_code="more_info", context=privileged_context
    )
    with pytest.raises(OrganizationConflictError):
        organization_service.approve(admin, organization_application, context=privileged_context)

    institution_service = InstitutionApplicationService()
    institution_application = institution_service.create(
        applicant,
        approved_organization,
        {"proposed_institution_name": "Resubmission School", "institution_type": "primary_school"},
    )
    institution_application = institution_service.submit(applicant, institution_application)
    institution_application = institution_service.request_changes(
        admin, institution_application, reason_code="more_info", context=privileged_context
    )
    with pytest.raises(OrganizationConflictError):
        institution_service.approve(admin, institution_application, context=privileged_context)
