import threading

import pytest
from django.db import IntegrityError

from apps.identity.exceptions import IdentityConflictError
from apps.identity.models import SecurityEvent, User
from apps.identity.services.registration_service import RegistrationService
from apps.identity.tests.conftest import (
    PASSWORD,
    auth_client_for,
    create_verified_user,
    login,
    register,
    unique_email,
    unique_phone,
)

pytestmark = pytest.mark.django_db


def test_identity_summary_does_not_expose_credentials_or_tokens():
    user = create_verified_user()
    client, tokens = auth_client_for(user)
    response = client.get("/api/v1/identity/me/")
    assert response.status_code == 200
    serialized = str(response.json()["data"]).lower()
    assert PASSWORD.lower() not in serialized
    assert tokens["refresh"] not in serialized
    assert "password" not in response.json()["data"]


def test_security_history_is_owner_scoped_and_records_login():
    user = create_verified_user()
    client, _ = auth_client_for(user)
    response = client.get("/api/v1/identity/me/security-events/")
    assert response.status_code == 200
    event_types = {event["event_type"] for event in response.json()["data"]}
    assert "login_success" in event_types
    assert SecurityEvent.objects.filter(user=user, event_type="login_success").exists()


def test_security_events_do_not_store_passwords_otps_or_tokens():
    user = create_verified_user()
    client, tokens = auth_client_for(user)
    client.get("/api/v1/identity/me/")
    for event in SecurityEvent.objects.filter(user=user):
        serialized = str(event.safe_metadata).lower()
        assert PASSWORD.lower() not in serialized
        assert tokens["refresh"] not in serialized
        assert "otp" not in serialized or "code" not in serialized


def test_contact_email_change_requires_verification_and_updates_identifier():
    user = create_verified_user()
    client, _ = auth_client_for(user)
    new_email = unique_email("new-contact")
    start = client.post("/api/v1/identity/me/email/change/", {"value": new_email}, format="json")
    assert start.status_code == 201, start.content
    code = start.json()["data"]["development_otp"]
    user.refresh_from_db()
    assert user.email != new_email
    finish = client.post(
        "/api/v1/identity/me/email/change/", {"value": new_email, "code": code}, format="json"
    )
    assert finish.status_code == 200, finish.content
    user.refresh_from_db()
    assert user.email == new_email
    assert user.email_verified_at is not None


def test_contact_phone_change_requires_verification_and_updates_identifier():
    user = create_verified_user()
    client, _ = auth_client_for(user)
    new_phone = unique_phone()
    start = client.post("/api/v1/identity/me/phone/change/", {"value": new_phone}, format="json")
    assert start.status_code == 201, start.content
    code = start.json()["data"]["development_otp"]
    finish = client.post(
        "/api/v1/identity/me/phone/change/", {"value": new_phone, "code": code}, format="json"
    )
    assert finish.status_code == 200, finish.content
    user.refresh_from_db()
    assert user.phone_number == new_phone
    assert user.phone_verified_at is not None


def test_deactivate_revokes_sessions():
    user = create_verified_user()
    client, _ = auth_client_for(user)
    response = client.post("/api/v1/identity/me/deactivate/")
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.account_status == "deactivated"
    assert client.get("/api/v1/identity/me/").status_code == 401


@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicate_registration_creates_only_one_user():
    email = unique_email("race")
    results = []
    errors = []

    def worker():
        try:
            user, _challenge, _code = RegistrationService().register_user(
                {
                    "email": email,
                    "password": PASSWORD,
                    "password_confirm": PASSWORD,
                    "preferred_channel": "email",
                }
            )
            results.append(user.id)
        except (IdentityConflictError, IntegrityError) as exc:
            errors.append(type(exc).__name__)
        finally:
            from django.db import connection

            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(results) == 1
    assert len(errors) == 1
    assert User.objects.filter(email=email).count() == 1


def test_deactivated_account_reactivation_requires_password_and_otp(api_client):
    user = create_verified_user()
    client, _ = auth_client_for(user)
    assert client.post("/api/v1/identity/me/deactivate/").status_code == 200
    start = api_client.post(
        "/api/v1/identity/me/reactivate/",
        {"identifier": user.email, "password": PASSWORD},
        format="json",
    )
    assert start.status_code == 201, start.content
    code = start.json()["data"]["development_otp"]
    finish = api_client.post(
        "/api/v1/identity/me/reactivate/",
        {"identifier": user.email, "password": PASSWORD, "code": code},
        format="json",
    )
    assert finish.status_code == 200, finish.content
    user.refresh_from_db()
    assert user.account_status == "active"


def test_registration_rate_limit_returns_429(api_client):
    email = unique_email("limited")
    payload = {
        "email": email,
        "password": PASSWORD,
        "password_confirm": PASSWORD,
        "preferred_channel": "email",
    }
    statuses = [
        api_client.post("/api/v1/identity/register/", payload, format="json").status_code
        for _ in range(9)
    ]
    assert statuses[0] == 201
    assert 409 in statuses[1:]
    assert statuses[-1] == 429


def test_production_never_uses_console_otp_adapter(settings):
    settings.ENVIRONMENT = "production"
    settings.DEBUG = False
    settings.IDENTITY_OTP_CONSOLE_DELIVERY = True
    from apps.identity.adapters.otp_delivery.console import ConsoleOTPDeliveryAdapter
    from apps.identity.services.verification_service import VerificationService

    assert not isinstance(VerificationService()._adapter("email"), ConsoleOTPDeliveryAdapter)


def test_otp_is_not_exposed_when_development_exposure_disabled(api_client, settings):
    settings.IDENTITY_EXPOSE_DEVELOPMENT_OTP = False
    response, _payload = register(api_client)
    assert response.status_code == 201
    assert "development_otp" not in response.json()["data"]


def test_new_ip_successful_login_records_suspicious_risk_signal(api_client):
    user = create_verified_user()
    first = login(api_client, user.email)
    assert first.status_code == 200
    response = api_client.post(
        "/api/v1/identity/login/",
        {"identifier": user.email, "password": PASSWORD},
        format="json",
        REMOTE_ADDR="203.0.113.10",
    )
    assert response.status_code == 200
    event = SecurityEvent.objects.filter(user=user, event_type="suspicious_login").latest(
        "occurred_at"
    )
    assert "new_ip_address" in event.safe_metadata["risk_signals"]
