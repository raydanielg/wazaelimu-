import pytest
from rest_framework.test import APIClient

from apps.organizations.services.organization_application_service import (
    OrganizationApplicationService,
)


@pytest.fixture
def client():
    return APIClient()


@pytest.mark.django_db
def test_organization_application_create_api_ignores_protected_fields(client, applicant):
    client.force_authenticate(applicant)
    response = client.post(
        "/api/v1/organizations/applications/",
        {
            "proposed_name": "API Org",
            "proposed_type": "education_group",
            "country_code": "tz",
            "status": "approved",
            "organization": "forged",
            "decision_reason_code": "forged",
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    data = response.json()["data"]
    assert data["status"] == "draft"
    assert data["organization"] is None


@pytest.mark.django_db
def test_organization_application_idor_denied(client, applicant, other_user):
    app = OrganizationApplicationService().create(
        applicant,
        {"proposed_name": "IDOR Org", "proposed_type": "education_group", "country_code": "tz"},
    )
    client.force_authenticate(other_user)
    response = client.get(f"/api/v1/organizations/applications/{app.id}/")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ORGANIZATION_PERMISSION_DENIED"


@pytest.mark.django_db
def test_my_organizations_only_returns_accessible_tenants(
    client, applicant, other_user, approved_organization
):
    client.force_authenticate(applicant)
    response = client.get("/api/v1/organizations/me/")
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["data"]]
    assert str(approved_organization.id) in ids
    client.force_authenticate(other_user)
    response = client.get("/api/v1/organizations/me/")
    assert str(approved_organization.id) not in [item["id"] for item in response.json()["data"]]


@pytest.mark.django_db
def test_admin_organization_queue_forbidden_for_normal_user(client, applicant):
    client.force_authenticate(applicant)
    response = client.get("/api/v1/admin/organizations/applications/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_public_organization_does_not_expose_private_fields(client, approved_organization):
    approved_organization.public_visibility = "public"
    approved_organization.save(update_fields=("public_visibility", "updated_at"))
    response = client.get(f"/api/v1/organizations/public/{approved_organization.id}/")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["display_name"] == approved_organization.display_name
    assert "application_status" not in data
    assert "created_by" not in data
    assert "audit" not in data


def test_openapi_schema_includes_creator_affiliation_approval_timestamp(client):
    response = client.get("/api/schema/?format=json")

    assert response.status_code == 200
    properties = response.json()["components"]["schemas"]["CreatorAffiliation"]["properties"]
    assert "approved_at" in properties


@pytest.mark.django_db
def test_organization_detail_hierarchy_and_nested_institution_api(
    client, applicant, approved_organization
):
    client.force_authenticate(applicant)
    response = client.get(f"/api/v1/organizations/{approved_organization.id}/")
    assert response.status_code == 200, response.json()
    response = client.get(f"/api/v1/organizations/{approved_organization.id}/hierarchy/")
    assert response.status_code == 200, response.json()
    assert response.json()["data"]["organization"]["id"] == str(approved_organization.id)
    response = client.post(
        f"/api/v1/organizations/{approved_organization.id}/institutions/",
        {"proposed_institution_name": "API Nested School", "institution_type": "primary_school"},
        format="json",
    )
    assert response.status_code == 201, response.json()
    assert response.json()["data"]["status"] == "draft"


@pytest.mark.django_db
def test_branch_create_and_detail_api(client, applicant, approved_institution):
    client.force_authenticate(applicant)
    response = client.post(
        f"/api/v1/institutions/{approved_institution.id}/branches/",
        {
            "name": "API Campus",
            "branch_code": "API",
            "is_primary": True,
            "address": {
                "country_code": "tz",
                "region": "Dar es Salaam",
                "city_or_town": "Dar es Salaam",
                "locality": "Ilala",
                "street_address": "1 Test Street",
                "latitude": "-6.800000",
                "longitude": "39.280000",
            },
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    branch_id = response.json()["data"]["id"]
    response = client.get(f"/api/v1/institutions/branches/{branch_id}/")
    assert response.status_code == 200
    assert response.json()["data"]["branch_code"] == "API"
    assert response.json()["data"]["address"]["country_code"] == "TZ"


@pytest.mark.django_db
def test_legal_entity_create_api_masks_sensitive_values_for_owner_without_sensitive_grant(
    client, applicant, approved_organization
):
    client.force_authenticate(applicant)
    response = client.post(
        f"/api/v1/organizations/{approved_organization.id}/legal-entities/",
        {
            "legal_name": "API Legal Ltd",
            "legal_form": "registered_company",
            "registration_country_code": "tz",
            "registration_number": "APIREG",
            "tax_reference": "APITIN",
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    assert response.json()["data"]["registration_number"] is None
    assert response.json()["data"]["tax_reference"] is None


@pytest.mark.django_db
def test_nested_organization_verification_evidence_api(client, applicant, approved_organization):
    client.force_authenticate(applicant)
    response = client.get(f"/api/v1/organizations/{approved_organization.id}/verification/")
    assert response.status_code == 200, response.json()
    assert response.json()["data"]["case"]["status"] in {"pending", "in_review"}
    response = client.post(
        f"/api/v1/organizations/{approved_organization.id}/verification/",
        {"evidence_type": "organizational_identity", "evidence_reference": "api-evidence-001"},
        format="json",
    )
    assert response.status_code == 201, response.json()
    assert response.json()["data"]["verification_status"] == "pending"
