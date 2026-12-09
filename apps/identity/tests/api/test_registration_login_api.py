import pytest

from apps.identity.models import User
from apps.identity.tests.conftest import (
    login,
    register,
    registration_payload,
    unique_email,
    unique_phone,
    verify_registration,
)

pytestmark = pytest.mark.django_db


def test_registration_creates_pending_user_and_never_returns_password(api_client):
    response, payload = register(api_client)
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["success"] is True
    assert body["data"]["account_status"] == "pending_verification"
    assert "password" not in str(body["data"]).lower()
    assert "development_otp" in body["data"]


def test_registration_rejects_missing_identifier(api_client):
    payload = registration_payload()
    payload.pop("email")
    response = api_client.post("/api/v1/identity/register/", payload, format="json")
    assert response.status_code == 400


def test_registration_rejects_weak_password(api_client):
    response, _ = register(api_client, password="123456", password_confirm="123456")
    assert response.status_code == 400
    assert response.json()["success"] is False


def test_duplicate_registration_returns_conflict(api_client):
    email = unique_email()
    first, _ = register(api_client, email=email)
    assert first.status_code == 201
    second, _ = register(api_client, email=email.upper())
    assert second.status_code == 409


def test_public_registration_mass_assignment_is_ignored(api_client):
    response, payload = register(
        api_client, is_superuser=True, is_staff=True, account_status="active", mfa_required=True
    )
    assert response.status_code == 201
    user = User.objects.get(email=payload["email"].lower())
    assert not user.is_superuser and not user.is_staff and not user.mfa_required
    assert user.account_status == "pending_verification"


def test_unverified_account_cannot_login(api_client):
    response, payload = register(api_client)
    assert response.status_code == 201
    result = login(api_client, payload["email"])
    assert result.status_code == 403
    assert result.json()["error"]["code"] == "ACCOUNT_VERIFICATION_REQUIRED"


def test_verified_user_can_login_with_email(api_client):
    response, payload = register(api_client)
    verification = verify_registration(api_client, response, payload)
    assert verification.status_code == 200, verification.content
    result = login(api_client, payload["email"])
    assert result.status_code == 200, result.content
    data = result.json()["data"]
    assert data["tokens"]["access"] and data["tokens"]["refresh"]
    assert data["user"]["is_verified"] is True


def test_verified_user_can_login_with_phone(api_client):
    phone = unique_phone()
    response, payload = register(api_client, email=None, phone=phone, preferred_channel="phone")
    assert response.status_code == 201, response.content
    verification = verify_registration(api_client, response, payload)
    assert verification.status_code == 200
    assert login(api_client, phone).status_code == 200


def test_unknown_identifier_and_wrong_password_use_generic_error(api_client):
    response, payload = register(api_client)
    verify_registration(api_client, response, payload)
    wrong = login(api_client, payload["email"], "WrongPassword!2026")
    unknown = login(api_client, unique_email(), "WrongPassword!2026")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_failed_login_protection_locks_account_temporarily(api_client):
    response, payload = register(api_client)
    verify_registration(api_client, response, payload)
    for _ in range(5):
        result = login(api_client, payload["email"], "WrongPassword!2026")
    user = User.objects.get(email=payload["email"].lower())
    assert result.status_code == 401
    assert user.failed_login_count >= 5
    assert user.locked_until is not None


def test_registration_eligibility_policy_can_block_email_domain(api_client):
    from apps.core.models import PlatformPolicy

    PlatformPolicy.objects.create(
        key="identity.registration",
        name="Identity registration",
        policy_type="registration",
        configuration={"blocked_email_domains": ["blocked.example"]},
        is_active=True,
    )
    response, _ = register(api_client, email="student@blocked.example")
    assert response.status_code == 400
    assert "not eligible" in response.json()["error"]["message"]


def test_repeated_failed_logins_progressively_extend_lockout(api_client):
    from datetime import timedelta

    from django.utils import timezone

    response, payload = register(api_client)
    verify_registration(api_client, response, payload)
    user = User.objects.get(email=payload["email"].lower())
    user.failed_login_count = 5
    user.locked_until = timezone.now() - timedelta(seconds=1)
    user.account_status = "active"
    user.save(update_fields=("failed_login_count", "locked_until", "account_status"))
    result = login(api_client, payload["email"], "WrongPassword!2026")
    assert result.status_code == 401
    user.refresh_from_db()
    remaining = (user.locked_until - timezone.now()).total_seconds()
    assert remaining > 15 * 60
    assert remaining <= 30 * 60


def test_combined_email_and_phone_registration(api_client):
    phone = unique_phone()
    response, payload = register(api_client, phone=phone, preferred_channel="email")
    assert response.status_code == 201, response.content
    user = User.objects.get(email=payload["email"].lower())
    assert user.phone_number == phone
    verification = verify_registration(api_client, response, payload)
    assert verification.status_code == 200
    user.refresh_from_db()
    assert user.account_status == "active"
    assert user.email_verified_at is not None


def test_require_all_contacts_policy_delays_activation_until_phone_verified(api_client):
    from apps.core.models import PlatformPolicy

    PlatformPolicy.objects.create(
        key="identity.registration",
        name="Identity registration",
        policy_type="registration",
        configuration={"require_all_contacts": True},
        is_active=True,
    )
    phone = unique_phone()
    response, payload = register(api_client, phone=phone, preferred_channel="email")
    assert response.status_code == 201, response.content
    verification = verify_registration(api_client, response, payload)
    assert verification.status_code == 200
    user = User.objects.get(email=payload["email"].lower())
    assert user.account_status == "pending_verification"

    resend = api_client.post(
        "/api/v1/identity/resend-otp/",
        {"destination": phone, "destination_type": "phone", "purpose": "phone_verification"},
        format="json",
    )
    assert resend.status_code == 201, resend.content
    finish = api_client.post(
        "/api/v1/identity/verify-phone/",
        {"destination": phone, "code": resend.json()["data"]["development_otp"]},
        format="json",
    )
    assert finish.status_code == 200, finish.content
    user.refresh_from_db()
    assert user.account_status == "active"
    assert user.phone_verified_at is not None


def test_registration_feature_flag_can_disable_registration(api_client):
    from apps.core.models import FeatureFlag

    FeatureFlag.objects.create(
        key="identity.registration_enabled",
        name="Identity registration",
        is_enabled=False,
        default_value=False,
    )
    response, _ = register(api_client)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "REGISTRATION_DISABLED"


def test_login_feature_flag_can_disable_login(api_client):
    from apps.core.models import FeatureFlag

    response, payload = register(api_client)
    verify_registration(api_client, response, payload)
    FeatureFlag.objects.create(
        key="identity.login_enabled", name="Identity login", is_enabled=False, default_value=False
    )
    result = login(api_client, payload["email"])
    assert result.status_code == 403
    assert result.json()["error"]["code"] == "LOGIN_DISABLED"
