import pytest

from apps.identity.tests.conftest import auth_client_for

pytestmark = pytest.mark.django_db


def test_own_profile_api(customer_user):
    client, _ = auth_client_for(customer_user)
    r = client.get("/api/v1/users/me/profile/")
    assert r.status_code == 200, r.content
    r = client.patch("/api/v1/users/me/profile/", {"display_name": "Asha"}, format="json")
    assert r.status_code == 200, r.content
    assert r.json()["data"]["display_name"] == "Asha"


def test_user_without_role_denied(user):
    client, _ = auth_client_for(user)
    assert client.get("/api/v1/users/me/profile/").status_code == 403


def test_preferences_and_privacy_api(customer_user):
    client, _ = auth_client_for(customer_user)
    assert (
        client.patch(
            "/api/v1/users/me/preferences/", {"preferred_language": "sw"}, format="json"
        ).status_code
        == 200
    )
    assert (
        client.patch(
            "/api/v1/users/me/privacy/",
            {"profile_visibility": "public", "is_discoverable": True, "show_display_name": True},
            format="json",
        ).status_code
        == 200
    )


def test_customer_initialize_api(customer_user):
    client, _ = auth_client_for(customer_user)
    assert client.post(
        "/api/v1/users/me/customer-profile/initialize/", {}, format="json"
    ).status_code in (200, 201)


def test_public_profile_requires_privacy(customer_user):
    client, _ = auth_client_for(customer_user)
    assert client.get(f"/api/v1/users/public/{customer_user.id}/").status_code == 404


def test_invalid_update_returns_400(customer_user):
    client, _ = auth_client_for(customer_user)
    r = client.patch("/api/v1/users/me/profile/", {"display_name": "<b>x</b>"}, format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_PROFILE_DATA"
