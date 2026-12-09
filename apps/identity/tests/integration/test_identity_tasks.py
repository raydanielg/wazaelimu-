from datetime import timedelta

import pytest
from django.utils import timezone

from apps.identity.models import AuthSession, OTPChallenge, PasswordResetGrant
from apps.identity.tasks.otp_tasks import expire_otps_task
from apps.identity.tasks.security_tasks import clean_expired_reset_grants_task
from apps.identity.tasks.session_tasks import expire_sessions_task
from apps.identity.tests.conftest import create_verified_user, register

pytestmark = pytest.mark.django_db


def test_expire_otps_task_marks_only_expired_pending_challenges(api_client):
    response, _payload = register(api_client)
    challenge = OTPChallenge.objects.get(pk=response.json()["data"]["challenge_id"])
    challenge.expires_at = timezone.now() - timedelta(seconds=1)
    challenge.save(update_fields=("expires_at",))
    result = expire_otps_task()
    challenge.refresh_from_db()
    assert result["expired_otps"] >= 1
    assert challenge.status == "expired"


def test_expire_sessions_task_marks_expired_sessions():
    user = create_verified_user()
    session = AuthSession.objects.create(
        user=user, expires_at=timezone.now() - timedelta(seconds=1)
    )
    result = expire_sessions_task()
    session.refresh_from_db()
    assert result["expired_sessions"] >= 1
    assert session.status == "expired"


def test_clean_expired_reset_grants_task_deletes_old_grants():
    user = create_verified_user()
    grant = PasswordResetGrant.objects.create(
        user=user, grant_hash="x" * 64, expires_at=timezone.now() - timedelta(days=2)
    )
    result = clean_expired_reset_grants_task()
    assert result["deleted_reset_grants"] >= 1
    assert not PasswordResetGrant.objects.filter(pk=grant.pk).exists()


def test_otp_delivery_task_marks_challenge_failed_after_retry_exhaustion(monkeypatch):
    from celery.exceptions import MaxRetriesExceededError

    from apps.identity.adapters.otp_delivery.console import ConsoleOTPDeliveryAdapter
    from apps.identity.models import User
    from apps.identity.services.utils import encrypt_value
    from apps.identity.services.verification_service import VerificationService
    from apps.identity.tasks.otp_tasks import _deliver_otp

    class ExhaustedTask:
        max_retries = 3

        class request:
            retries = 3

        def retry(self, exc=None):
            raise MaxRetriesExceededError("retry limit reached")

    user = User.objects.create_user(
        username="otp-task-user", email="otp-task@example.com", password="Str0ng!Passw0rd2026"
    )
    challenge, _code = VerificationService().create_otp(
        user.email, "email", "email_verification", user=user
    )
    monkeypatch.setattr(
        ConsoleOTPDeliveryAdapter,
        "send",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("provider down")),
    )
    result = _deliver_otp(ExhaustedTask(), str(challenge.id), encrypt_value("123456"))
    challenge.refresh_from_db()
    assert result == {"delivered": False, "reason": "delivery_failed"}
    assert challenge.status == "failed"
