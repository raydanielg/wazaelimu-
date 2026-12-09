import pytest
from rest_framework.test import APIClient

from apps.identity.models import AuthSession, RefreshTokenRecord
from apps.identity.tests.conftest import (
    auth_client_for,
    create_verified_user,
    login,
)

pytestmark = pytest.mark.django_db


def login_tokens(api_client, user):
    response = login(api_client, user.email)
    assert response.status_code == 200, response.content
    return response.json()["data"]["tokens"]


def test_access_token_accesses_identity_summary(api_client):
    user = create_verified_user()
    tokens = login_tokens(api_client, user)
    response = api_client.get(
        "/api/v1/identity/me/", HTTP_AUTHORIZATION="Bearer " + tokens["access"]
    )
    assert response.status_code == 200
    assert response.json()["data"]["id"] == str(user.id)


def test_refresh_rotation_returns_new_refresh_token(api_client):
    user = create_verified_user()
    tokens = login_tokens(api_client, user)
    response = api_client.post(
        "/api/v1/identity/token/refresh/", {"refresh": tokens["refresh"]}, format="json"
    )
    assert response.status_code == 200, response.content
    rotated = response.json()["data"]["tokens"]
    assert rotated["refresh"] != tokens["refresh"]
    assert rotated["access"]


def test_refresh_reuse_is_detected_and_family_revoked(api_client):
    user = create_verified_user()
    tokens = login_tokens(api_client, user)
    first = api_client.post(
        "/api/v1/identity/token/refresh/", {"refresh": tokens["refresh"]}, format="json"
    )
    assert first.status_code == 200
    replay = api_client.post(
        "/api/v1/identity/token/refresh/", {"refresh": tokens["refresh"]}, format="json"
    )
    assert replay.status_code == 401
    newest = first.json()["data"]["tokens"]["refresh"]
    rejected = api_client.post(
        "/api/v1/identity/token/refresh/", {"refresh": newest}, format="json"
    )
    assert rejected.status_code == 401
    assert RefreshTokenRecord.objects.filter(user=user, revoked_at__isnull=False).count() >= 2


def test_malformed_jwt_is_rejected(api_client):
    response = api_client.get("/api/v1/identity/me/", HTTP_AUTHORIZATION="Bearer malformed-token")
    assert response.status_code == 401
    assert response.json()["success"] is False


def test_logout_revokes_session_and_rejects_access_token(api_client):
    user = create_verified_user()
    tokens = login_tokens(api_client, user)
    headers = {"HTTP_AUTHORIZATION": "Bearer " + tokens["access"]}
    assert api_client.post("/api/v1/identity/logout/", **headers).status_code == 204
    assert api_client.get("/api/v1/identity/me/", **headers).status_code == 401


def test_sessions_list_and_current_session(api_client):
    user = create_verified_user()
    tokens = login_tokens(api_client, user)
    headers = {"HTTP_AUTHORIZATION": "Bearer " + tokens["access"]}
    listing = api_client.get("/api/v1/identity/sessions/", **headers)
    assert listing.status_code == 200
    assert listing.json()["meta"]["pagination"]["count"] == 1
    current = api_client.get("/api/v1/identity/sessions/current/", **headers)
    assert current.status_code == 200
    assert current.json()["data"]["session_identifier"] == tokens["session_id"]


def test_user_cannot_revoke_another_users_session(api_client):
    owner = create_verified_user()
    intruder = create_verified_user()
    owner_tokens = login_tokens(APIClient(), owner)
    intruder_client, _ = auth_client_for(intruder)
    response = intruder_client.delete(f"/api/v1/identity/sessions/{owner_tokens['session_id']}/")
    assert response.status_code == 404
    assert AuthSession.objects.get(session_identifier=owner_tokens["session_id"]).status == "active"


def test_revoke_other_sessions_preserves_current(api_client):
    user = create_verified_user()
    first = login_tokens(APIClient(), user)
    second = login_tokens(APIClient(), user)
    response = api_client.post(
        "/api/v1/identity/sessions/revoke-others/", HTTP_AUTHORIZATION="Bearer " + second["access"]
    )
    assert response.status_code == 200
    assert response.json()["data"]["revoked_sessions"] == 1
    assert (
        api_client.get(
            "/api/v1/identity/me/", HTTP_AUTHORIZATION="Bearer " + second["access"]
        ).status_code
        == 200
    )
    assert (
        api_client.get(
            "/api/v1/identity/me/", HTTP_AUTHORIZATION="Bearer " + first["access"]
        ).status_code
        == 401
    )


def test_revoke_all_sessions_invalidates_current_and_others(api_client):
    user = create_verified_user()
    first = login_tokens(APIClient(), user)
    second = login_tokens(APIClient(), user)
    response = api_client.post(
        "/api/v1/identity/sessions/revoke-all/", HTTP_AUTHORIZATION="Bearer " + second["access"]
    )
    assert response.status_code == 200
    assert (
        api_client.get(
            "/api/v1/identity/me/", HTTP_AUTHORIZATION="Bearer " + first["access"]
        ).status_code
        == 401
    )
    assert (
        api_client.get(
            "/api/v1/identity/me/", HTTP_AUTHORIZATION="Bearer " + second["access"]
        ).status_code
        == 401
    )


def test_invalid_signature_access_token_is_rejected(api_client):
    user = create_verified_user()
    tokens = login_tokens(api_client, user)
    head, signature = tokens["access"].rsplit(".", 1)
    altered = head + "." + ("A" if signature[0] != "A" else "B") + signature[1:]
    assert (
        api_client.get("/api/v1/identity/me/", HTTP_AUTHORIZATION="Bearer " + altered).status_code
        == 401
    )


def test_expired_access_token_is_rejected(api_client, settings):
    import jwt

    from apps.identity.services.token_service import TokenService

    user = create_verified_user()
    tokens = login_tokens(api_client, user)
    claims = jwt.decode(tokens["access"], options={"verify_signature": False})
    claims["exp"] = claims["iat"] - 1
    expired = jwt.encode(claims, TokenService().signing_key(), algorithm="HS256")
    assert (
        api_client.get("/api/v1/identity/me/", HTTP_AUTHORIZATION="Bearer " + expired).status_code
        == 401
    )


def test_expired_refresh_token_is_rejected(api_client):
    from datetime import timedelta

    from django.utils import timezone

    user = create_verified_user()
    tokens = login_tokens(api_client, user)
    record = RefreshTokenRecord.objects.get(
        user=user, session__session_identifier=tokens["session_id"]
    )
    record.expires_at = timezone.now() - timedelta(seconds=1)
    record.save(update_fields=("expires_at",))
    response = api_client.post(
        "/api/v1/identity/token/refresh/", {"refresh": tokens["refresh"]}, format="json"
    )
    assert response.status_code == 401
