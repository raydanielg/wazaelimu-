import pytest
from rest_framework.test import APIClient

from apps.creators.models import CreatorProfile
from apps.creators.services.creator_service import CreatorOnboardingService


@pytest.fixture
def client():
    return APIClient()


@pytest.mark.django_db
def test_creator_application_create_and_me_api(client, applicant):
    client.force_authenticate(applicant)
    response = client.post("/api/v1/creators/applications/", {
        "creator_type": "teacher", "proposed_public_name": "API Teacher", "biography": "Science educator",
        "status": "approved", "decision_reason_code": "forged",
    }, format="json")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "CREATOR_VALIDATION_ERROR"
    response = client.post("/api/v1/creators/applications/", {
        "creator_type": "teacher", "proposed_public_name": "API Teacher", "biography": "Science educator",
    }, format="json")
    assert response.status_code == 201, response.json()
    assert response.json()["data"]["status"] == "draft"
    response = client.get("/api/v1/creators/applications/me/")
    assert response.status_code == 200
    assert response.json()["data"]["proposed_public_name"] == "API Teacher"


@pytest.mark.django_db
def test_creator_submit_api_and_idor_protection(client, applicant, other_user):
    app = CreatorOnboardingService().create_application(applicant, {"creator_type": "teacher", "proposed_public_name": "Owner Only"})
    client.force_authenticate(other_user)
    response = client.post(f"/api/v1/creators/applications/{app.id}/submit/")
    assert response.status_code == 403
    client.force_authenticate(applicant)
    response = client.post(f"/api/v1/creators/applications/{app.id}/submit/")
    assert response.status_code == 200, response.json()
    assert response.json()["data"]["status"] == "pending_review"


@pytest.mark.django_db
def test_creator_admin_queue_forbidden_for_applicant(client, applicant):
    client.force_authenticate(applicant)
    response = client.get("/api/v1/admin/creators/applications/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_public_creator_profile_does_not_expose_private_fields(client, applicant):
    CreatorProfile.objects.create(
        user=applicant, public_creator_name="Public Teacher", public_slug="public-teacher",
        operational_status="active", application_status="approved", verification_status="verified",
        public_profile_status="public", payout_profile_reference=None,
    )
    response = client.get("/api/v1/creators/public/public-teacher/")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["public_creator_name"] == "Public Teacher"
    assert "payout_profile_reference" not in data
    assert "application_data" not in data
    assert "user" not in data
