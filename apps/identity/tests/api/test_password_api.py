import pytest

from apps.identity.tests.conftest import PASSWORD, auth_client_for, create_verified_user, login

pytestmark = pytest.mark.django_db

NEW_PASSWORD = "N3w!SecurePassword2027"


def test_password_change_success_and_revokes_other_access(api_client):
    user = create_verified_user()
    client, tokens = auth_client_for(user)
    response = client.post(
        "/api/v1/identity/password/change/",
        {
            "current_password": PASSWORD,
            "new_password": NEW_PASSWORD,
            "new_password_confirm": NEW_PASSWORD,
        },
        format="json",
    )
    assert response.status_code == 200, response.content
    assert client.get("/api/v1/identity/me/").status_code == 401
    assert login(api_client, user.email, NEW_PASSWORD).status_code == 200


def test_password_change_rejects_wrong_current_password():
    user = create_verified_user()
    client, _ = auth_client_for(user)
    response = client.post(
        "/api/v1/identity/password/change/",
        {
            "current_password": "WrongPassword!2026",
            "new_password": NEW_PASSWORD,
            "new_password_confirm": NEW_PASSWORD,
        },
        format="json",
    )
    assert response.status_code == 401


def test_password_reset_full_flow_and_single_use_grant(api_client):
    user = create_verified_user()
    request_response = api_client.post(
        "/api/v1/identity/password/reset/request/", {"identifier": user.email}, format="json"
    )
    assert request_response.status_code == 201, request_response.content
    code = request_response.json()["data"]["development_otp"]
    verify_response = api_client.post(
        "/api/v1/identity/password/reset/verify/",
        {"destination": user.email, "destination_type": "email", "code": code},
        format="json",
    )
    assert verify_response.status_code == 200, verify_response.content
    grant = verify_response.json()["data"]["reset_grant"]
    payload = {
        "identifier": user.email,
        "grant": grant,
        "new_password": NEW_PASSWORD,
        "new_password_confirm": NEW_PASSWORD,
    }
    confirm = api_client.post("/api/v1/identity/password/reset/confirm/", payload, format="json")
    assert confirm.status_code == 200, confirm.content
    reuse = api_client.post("/api/v1/identity/password/reset/confirm/", payload, format="json")
    assert reuse.status_code == 401
    assert login(api_client, user.email, NEW_PASSWORD).status_code == 200


def test_password_reset_request_is_generic_for_unknown_identifier(api_client):
    response = api_client.post(
        "/api/v1/identity/password/reset/request/",
        {"identifier": "missing@example.com"},
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["message"].startswith("If the identifier is eligible")
    assert "development_otp" not in response.json()["data"]


def test_expired_password_reset_grant_is_rejected(api_client):
    from datetime import timedelta

    from django.utils import timezone

    from apps.identity.models import PasswordResetGrant

    user = create_verified_user()
    request_response = api_client.post(
        "/api/v1/identity/password/reset/request/", {"identifier": user.email}, format="json"
    )
    code = request_response.json()["data"]["development_otp"]
    verify_response = api_client.post(
        "/api/v1/identity/password/reset/verify/",
        {"destination": user.email, "destination_type": "email", "code": code},
        format="json",
    )
    grant = verify_response.json()["data"]["reset_grant"]
    record = PasswordResetGrant.objects.filter(user=user).latest("created_at")
    record.expires_at = timezone.now() - timedelta(seconds=1)
    record.save(update_fields=("expires_at",))
    response = api_client.post(
        "/api/v1/identity/password/reset/confirm/",
        {
            "identifier": user.email,
            "grant": grant,
            "new_password": NEW_PASSWORD,
            "new_password_confirm": NEW_PASSWORD,
        },
        format="json",
    )
    assert response.status_code == 401


def test_password_reset_revokes_existing_sessions(api_client):
    user = create_verified_user()
    client, _tokens = auth_client_for(user)
    request_response = api_client.post(
        "/api/v1/identity/password/reset/request/", {"identifier": user.email}, format="json"
    )
    code = request_response.json()["data"]["development_otp"]
    verify_response = api_client.post(
        "/api/v1/identity/password/reset/verify/",
        {"destination": user.email, "destination_type": "email", "code": code},
        format="json",
    )
    grant = verify_response.json()["data"]["reset_grant"]
    confirm = api_client.post(
        "/api/v1/identity/password/reset/confirm/",
        {
            "identifier": user.email,
            "grant": grant,
            "new_password": NEW_PASSWORD,
            "new_password_confirm": NEW_PASSWORD,
        },
        format="json",
    )
    assert confirm.status_code == 200
    assert client.get("/api/v1/identity/me/").status_code == 401
