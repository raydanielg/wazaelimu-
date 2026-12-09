import re

import pyotp
import pytest

from apps.identity.models import MFADevice, RecoveryCode
from apps.identity.tests.conftest import auth_client_for, create_verified_user, login

pytestmark = pytest.mark.django_db


def setup_and_confirm_mfa(client):
    setup = client.post(
        "/api/v1/identity/mfa/setup/", {"device_name": "pytest authenticator"}, format="json"
    )
    assert setup.status_code == 201, setup.content
    uri = setup.json()["data"]["provisioning_uri"]
    secret = re.search(r"secret=([^&]+)", uri).group(1)
    code = pyotp.TOTP(secret).now()
    confirm = client.post(
        "/api/v1/identity/mfa/confirm/",
        {"device_id": setup.json()["data"]["device_id"], "code": code},
        format="json",
    )
    assert confirm.status_code == 200, confirm.content
    return setup.json()["data"]["device_id"], secret, confirm.json()["data"]["recovery_codes"]


def test_mfa_enrollment_confirm_status_and_encrypted_secret(api_client):
    user = create_verified_user()
    client, _ = auth_client_for(user)
    device_id, secret, recovery_codes = setup_and_confirm_mfa(client)
    assert len(recovery_codes) == 10
    status_response = client.get("/api/v1/identity/mfa/status/")
    assert status_response.status_code == 200
    assert status_response.json()["data"]["mfa_enabled"] is True
    device = MFADevice.objects.get(pk=device_id)
    assert device.encrypted_secret != secret
    assert RecoveryCode.objects.filter(user=user, used_at__isnull=True).count() == 10


def test_mfa_login_requires_challenge_then_issues_tokens(api_client):
    user = create_verified_user()
    client, _ = auth_client_for(user)
    _device_id, secret, _codes = setup_and_confirm_mfa(client)
    first = login(api_client, user.email)
    assert first.status_code == 200
    assert first.json()["data"]["mfa_required"] is True
    challenge = first.json()["data"]["challenge_token"]
    complete = api_client.post(
        "/api/v1/identity/mfa/complete-login/",
        {
            "challenge_token": challenge,
            "code": pyotp.TOTP(secret).now(),
            "method": "totp",
            "device": {"name": "pytest"},
        },
        format="json",
    )
    assert complete.status_code == 200, complete.content
    assert complete.json()["data"]["tokens"]["access"]


def test_mfa_invalid_code_is_rejected(api_client):
    user = create_verified_user()
    client, _ = auth_client_for(user)
    _device_id, _secret, _codes = setup_and_confirm_mfa(client)
    first = login(api_client, user.email)
    challenge = first.json()["data"]["challenge_token"]
    complete = api_client.post(
        "/api/v1/identity/mfa/complete-login/",
        {"challenge_token": challenge, "code": "000000", "method": "totp"},
        format="json",
    )
    assert complete.status_code == 400


def test_recovery_code_is_single_use(api_client):
    user = create_verified_user()
    client, _ = auth_client_for(user)
    _device_id, _secret, recovery_codes = setup_and_confirm_mfa(client)
    code = recovery_codes[0]
    first = login(api_client, user.email)
    complete = api_client.post(
        "/api/v1/identity/mfa/complete-login/",
        {
            "challenge_token": first.json()["data"]["challenge_token"],
            "code": code,
            "method": "recovery_code",
        },
        format="json",
    )
    assert complete.status_code == 200, complete.content
    second = login(api_client, user.email)
    replay = api_client.post(
        "/api/v1/identity/mfa/complete-login/",
        {
            "challenge_token": second.json()["data"]["challenge_token"],
            "code": code,
            "method": "recovery_code",
        },
        format="json",
    )
    assert replay.status_code == 400


def test_mfa_disable_requires_valid_step_up(api_client):
    user = create_verified_user()
    client, _ = auth_client_for(user)
    _device_id, secret, _codes = setup_and_confirm_mfa(client)
    invalid = client.post(
        "/api/v1/identity/mfa/disable/", {"code": "000000", "method": "totp"}, format="json"
    )
    assert invalid.status_code == 400
    valid = client.post(
        "/api/v1/identity/mfa/disable/",
        {"code": pyotp.TOTP(secret).now(), "method": "totp"},
        format="json",
    )
    assert valid.status_code == 200
    user.refresh_from_db()
    assert user.mfa_enabled is False


def test_mfa_login_challenge_is_single_use(api_client):
    user = create_verified_user()
    client, _ = auth_client_for(user)
    _device_id, secret, _codes = setup_and_confirm_mfa(client)
    first = login(api_client, user.email)
    challenge = first.json()["data"]["challenge_token"]
    payload = {"challenge_token": challenge, "code": pyotp.TOTP(secret).now(), "method": "totp"}
    assert (
        api_client.post("/api/v1/identity/mfa/complete-login/", payload, format="json").status_code
        == 200
    )
    assert (
        api_client.post("/api/v1/identity/mfa/complete-login/", payload, format="json").status_code
        == 401
    )


def test_mfa_setup_requires_recent_authentication(api_client):
    user = create_verified_user()
    client, _ = auth_client_for(user)
    session = user.auth_sessions.first()
    session.created_at = session.created_at - __import__("datetime").timedelta(minutes=31)
    session.save(update_fields=("created_at",))
    response = client.post(
        "/api/v1/identity/mfa/setup/", {"device_name": "old session"}, format="json"
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "RECENT_AUTH_REQUIRED"
