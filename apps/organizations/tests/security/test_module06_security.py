import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.organizations.exceptions import OrganizationPermissionDenied
from apps.organizations.models import OrganizationAuditEvent
from apps.organizations.services.institution_application_service import (
    InstitutionApplicationService,
)
from apps.organizations.services.legal_entity_service import LegalEntityService
from apps.organizations.services.organization_application_service import (
    OrganizationApplicationService,
)
from apps.organizations.services.organization_service import OrganizationService


@pytest.mark.django_db
def test_cross_tenant_organization_update_denied(other_user, approved_organization):
    with pytest.raises(OrganizationPermissionDenied):
        OrganizationService().update(
            other_user, approved_organization, {"display_name": "Intrusion"}
        )


@pytest.mark.django_db
def test_cross_tenant_legal_entity_creation_denied(other_user, approved_organization):
    with pytest.raises(OrganizationPermissionDenied):
        LegalEntityService().create(
            other_user,
            approved_organization,
            {
                "legal_name": "Intruder Ltd",
                "legal_form": "registered_company",
                "registration_country_code": "tz",
            },
        )


@pytest.mark.django_db
def test_cross_tenant_institution_registration_denied(other_user, approved_organization):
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
def test_sensitive_legal_identifiers_not_exposed_to_regular_org_member(
    applicant, approved_organization, privileged_context
):
    entity = LegalEntityService().create(
        applicant,
        approved_organization,
        {
            "legal_name": "Sensitive Ltd",
            "legal_form": "registered_company",
            "registration_country_code": "tz",
            "registration_number": "REGSECRET",
            "tax_reference": "TINSECRET",
        },
        context=privileged_context,
    )
    client = APIClient()
    client.force_authenticate(applicant)
    response = client.get(f"/api/v1/organizations/legal-entities/{entity.id}/")
    assert response.status_code == 200
    assert response.json()["data"]["registration_number"] is None
    assert response.json()["data"]["tax_reference"] is None


@pytest.mark.django_db
def test_security_actions_write_safe_audit_events(applicant, admin, privileged_context):
    service = OrganizationApplicationService()
    app = service.create(
        applicant,
        {"proposed_name": "Audit Org", "proposed_type": "education_group", "country_code": "tz"},
    )
    app = service.submit(applicant, app)
    service.approve(admin, app, context=privileged_context)
    cache.clear()
    actions = list(OrganizationAuditEvent.objects.values_list("action", flat=True))
    assert "organization.application_created" in actions
    assert "organization.application_approved" in actions
    event = OrganizationAuditEvent.objects.get(action="organization.application_approved")
    assert "token" not in str(event.new_state).lower()
    assert "password" not in str(event.new_state).lower()
