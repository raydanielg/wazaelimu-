import pytest

from apps.identity.tests.conftest import auth_client_for, login

pytestmark = pytest.mark.django_db


def test_identity_login_and_me_still_work_with_rbac_installed(rbac_user):
    client, _ = auth_client_for(rbac_user)
    response = client.get("/api/v1/identity/me/")
    assert response.status_code == 200, response.content
    assert response.json()["data"]["email"] == rbac_user.email


def test_identity_rejects_invalid_password_with_rbac_installed(api_client, rbac_user):
    response = login(api_client, rbac_user.email, "WrongPassword!2026")
    assert response.status_code == 401
