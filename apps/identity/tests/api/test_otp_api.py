from datetime import timedelta

import pytest
from django.utils import timezone

from apps.identity.models import OTPChallenge
from apps.identity.tests.conftest import PASSWORD, register

pytestmark = pytest.mark.django_db


def test_wrong_otp_is_rejected_and_attempts_increment(api_client):
    response, payload = register(api_client)
    challenge_id = response.json()["data"]["challenge_id"]
    result = api_client.post(
        "/api/v1/identity/verify-contact/",
        {
            "destination": payload["email"],
            "destination_type": "email",
            "purpose": "email_verification",
            "code": "000000",
        },
        format="json",
    )
    assert result.status_code == 400
    assert OTPChallenge.objects.get(pk=challenge_id).attempts == 1


def test_otp_is_single_use(api_client):
    response, payload = register(api_client)
    code = response.json()["data"]["development_otp"]
    body = {
        "destination": payload["email"],
        "destination_type": "email",
        "purpose": "email_verification",
        "code": code,
    }
    assert (
        api_client.post("/api/v1/identity/verify-contact/", body, format="json").status_code == 200
    )
    assert (
        api_client.post("/api/v1/identity/verify-contact/", body, format="json").status_code == 400
    )


def test_otp_is_purpose_bound(api_client):
    response, payload = register(api_client)
    code = response.json()["data"]["development_otp"]
    result = api_client.post(
        "/api/v1/identity/verify-contact/",
        {
            "destination": payload["email"],
            "destination_type": "email",
            "purpose": "password_reset",
            "code": code,
        },
        format="json",
    )
    assert result.status_code == 400


def test_expired_otp_fails(api_client):
    response, payload = register(api_client)
    challenge = OTPChallenge.objects.get(pk=response.json()["data"]["challenge_id"])
    challenge.expires_at = timezone.now() - timedelta(seconds=1)
    challenge.save(update_fields=("expires_at",))
    result = api_client.post(
        "/api/v1/identity/verify-contact/",
        {
            "destination": payload["email"],
            "destination_type": "email",
            "purpose": "email_verification",
            "code": response.json()["data"]["development_otp"],
        },
        format="json",
    )
    assert result.status_code == 400


def test_resend_cooldown_is_enforced(api_client):
    response, payload = register(api_client)
    assert response.status_code == 201
    result = api_client.post(
        "/api/v1/identity/resend-otp/",
        {
            "destination": payload["email"],
            "destination_type": "email",
            "purpose": "email_verification",
        },
        format="json",
    )
    assert result.status_code == 400
    assert "wait" in result.json()["error"]["message"].lower()


def test_otp_max_attempts_invalidates_challenge(api_client):
    response, payload = register(api_client)
    challenge_id = response.json()["data"]["challenge_id"]
    body = {
        "destination": payload["email"],
        "destination_type": "email",
        "purpose": "email_verification",
        "code": "000000",
    }
    for _ in range(5):
        result = api_client.post("/api/v1/identity/verify-contact/", body, format="json")
        assert result.status_code == 400
    correct = dict(body, code=response.json()["data"]["development_otp"])
    assert (
        api_client.post("/api/v1/identity/verify-contact/", correct, format="json").status_code
        == 400
    )
    assert OTPChallenge.objects.get(pk=challenge_id).status == "failed"


def test_otp_delivery_failure_marks_challenge_failed(monkeypatch, settings):
    from apps.identity.adapters.otp_delivery.console import ConsoleOTPDeliveryAdapter
    from apps.identity.exceptions import OTPError
    from apps.identity.models import User
    from apps.identity.services.verification_service import VerificationService

    settings.DEBUG = True
    settings.ENVIRONMENT = "development"
    settings.IDENTITY_OTP_CONSOLE_DELIVERY = True
    user = User.objects.create_user(
        username="delivery-user", email="delivery@example.com", password=PASSWORD
    )
    monkeypatch.setattr(
        ConsoleOTPDeliveryAdapter,
        "send",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("provider down")),
    )
    with pytest.raises(OTPError):
        VerificationService().create_otp(user.email, "email", "email_verification", user=user)
    challenge = OTPChallenge.objects.get(user=user, purpose="email_verification")
    assert challenge.status == "failed"


@pytest.mark.django_db(transaction=True)
def test_concurrent_otp_verification_allows_only_one_success():
    import threading

    from apps.identity.models import User
    from apps.identity.services.verification_service import VerificationService

    user = User.objects.create_user(
        username="otp-race-user", email="otp-race@example.com", password=PASSWORD
    )
    service = VerificationService()
    _challenge, code = service.create_otp(user.email, "email", "email_verification", user=user)
    outcomes = []

    def worker():
        try:
            service.verify_otp(user.email, "email", "email_verification", code)
            outcomes.append("success")
        except Exception:
            outcomes.append("failure")
        finally:
            from django.db import connection

            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["failure", "success"]
