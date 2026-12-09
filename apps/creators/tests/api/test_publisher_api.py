import pytest
from rest_framework.test import APIClient


@pytest.fixture
def client():
    return APIClient()


@pytest.mark.django_db
def test_publisher_application_create_api_rejects_protected_fields(client, applicant):
    client.force_authenticate(applicant)
    response = client.post("/api/v1/publishers/applications/", {
        "proposed_publisher_name": "API Books", "proposed_legal_business_name": "API Books Ltd",
        "publisher_type": "educational_publisher", "business_description": "Books",
        "status": "approved", "business_registration_reference": "SHOULD-NOT-BE-HERE",
    }, format="json")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "CREATOR_VALIDATION_ERROR"
    response = client.post("/api/v1/publishers/applications/", {
        "proposed_publisher_name": "API Books", "proposed_legal_business_name": "API Books Ltd",
        "publisher_type": "educational_publisher", "business_description": "Books",
    }, format="json")
    assert response.status_code == 201, response.json()
    assert response.json()["data"]["status"] == "draft"
    assert "business_registration_reference" not in response.json()["data"]


@pytest.mark.django_db
def test_publisher_application_idor_protection(client, applicant, other_user):
    client.force_authenticate(applicant)
    created = client.post("/api/v1/publishers/applications/", {
        "proposed_publisher_name": "Owner Books", "proposed_legal_business_name": "Owner Books Ltd",
    }, format="json")
    app_id = created.json()["data"]["id"]
    client.force_authenticate(other_user)
    response = client.get(f"/api/v1/publishers/applications/{app_id}/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_publisher_admin_queue_forbidden_for_applicant(client, applicant):
    client.force_authenticate(applicant)
    response = client.get("/api/v1/admin/publishers/applications/")
    assert response.status_code == 403
