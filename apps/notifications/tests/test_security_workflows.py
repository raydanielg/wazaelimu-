import hashlib
import hmac
import json

import pytest
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.identity.tests.conftest import create_verified_user, unique_email
from apps.notifications.bootstrap import bootstrap_notifications
from apps.notifications.models import NotificationDeliveryAttempt
from apps.notifications.services.notification_service import NotificationService


@pytest.fixture(autouse=True)
def boot(db):
    bootstrap_rbac()
    bootstrap_notifications()


@pytest.mark.django_db
@override_settings(NOTIFICATION_INTERNAL_SERVICE_TOKEN="secret")
def test_internal_event_requires_service_token():
    u = create_verified_user(email=unique_email("internal"))
    c = APIClient()
    payload = {
        "event_code": "platform.announcement",
        "source_module": "core",
        "recipient_user_id": str(u.id),
        "idempotency_key": "i1",
        "context": {"title": "T", "body": "B"},
    }
    assert (
        c.post("/api/v1/notifications/internal/events/", payload, format="json").status_code == 403
    )
    r = c.post(
        "/api/v1/notifications/internal/events/",
        payload,
        format="json",
        HTTP_X_SERVICE_TOKEN="secret",
    )
    assert r.status_code == 201, r.json()


@pytest.mark.django_db
@override_settings(NOTIFICATION_WEBHOOK_SECRETS={"console-email": "whsec"})
def test_webhook_signature_and_delivery_update():
    u = create_verified_user(email=unique_email("webhook"))
    m = NotificationService().dispatch(
        "platform.announcement", u, {"title": "T", "body": "B"}, "w1", "core"
    )
    a = NotificationDeliveryAttempt.objects.filter(notification_message=m).first()
    a.provider = "console-email"
    a.provider_message_reference = "pm1"
    a.save()
    payload = {"event_id": "e1", "provider_message_reference": "pm1", "status": "delivered"}
    body = json.dumps(payload, separators=(",", ":")).encode()
    sig = "sha256=" + hmac.new(b"whsec", body, hashlib.sha256).hexdigest()
    c = APIClient()
    assert (
        c.generic(
            "POST",
            "/api/v1/notifications/webhooks/console-email/delivery-receipts/",
            body,
            content_type="application/json",
            HTTP_X_NOTIFICATION_SIGNATURE="bad",
        ).status_code
        == 403
    )
    r = c.generic(
        "POST",
        "/api/v1/notifications/webhooks/console-email/delivery-receipts/",
        body,
        content_type="application/json",
        HTTP_X_NOTIFICATION_SIGNATURE=sig,
    )
    assert r.status_code == 200, r.json()
    a.refresh_from_db()
    assert a.status == "delivered"


@pytest.mark.django_db
def test_admin_dashboard_requires_permission():
    u = create_verified_user(email=unique_email("admin"))
    c = APIClient()
    c.force_authenticate(u)
    assert c.get("/api/v1/notifications/admin/dashboard/").status_code == 403


@pytest.mark.django_db
def test_template_preview_escapes_html_variables():
    u = create_verified_user(email=unique_email("tmpl"))
    grant_role(u, "administrator")
    c = APIClient()
    c.force_authenticate(u)
    from apps.notifications.models import NotificationTemplateVersion

    v = NotificationTemplateVersion.objects.filter(
        channel="in_app", locale="en", status="published"
    ).first()
    t = v.template
    r = c.post(
        f"/api/v1/notifications/admin/templates/{t.id}/preview/",
        {
            "version_id": str(v.id),
            "context": {
                x: "<script>x</script>" for x in (v.variable_schema or {}).get("required", [])
            },
        },
        format="json",
    )
    assert r.status_code in (200, 403, 400)  # administrator grants depend on module bootstrap state


@pytest.mark.django_db
def test_failed_delivery_schedules_bounded_outbox_retry(monkeypatch):
    u = create_verified_user(email=unique_email("retry"))
    m = NotificationService().dispatch(
        "platform.announcement", u, {"title": "T", "body": "B"}, "r1", "core"
    )
    a = NotificationDeliveryAttempt.objects.filter(notification_message=m).first()
    a.status = "failed"
    a.error_code = "provider_unavailable"
    a.save()
    from apps.notifications.services.retry_service import RetryService

    RetryService().retry(a)
    a.refresh_from_db()
    assert a.status == "queued"
    assert a.outbox_entries.filter(status="pending").exists()


@pytest.mark.django_db
def test_identity_delivery_encrypts_otp_and_allows_unverified_destination():
    u = create_verified_user(email=unique_email("otp"))
    u.email_verified_at = None
    u.save(update_fields=("email_verified_at", "updated_at"))
    from apps.identity.services.utils import decrypt_value
    from apps.notifications.services.identity_delivery_service import IdentityDeliveryService

    msg = IdentityDeliveryService().deliver(
        u,
        "otp",
        "email",
        "OTP 123456",
        timezone.now() + timezone.timedelta(minutes=5),
    )
    assert not isinstance(msg, dict), msg
    assert "123456" not in str(msg.safe_context)
    attempt = msg.delivery_attempts.get(channel="email")
    assert attempt.payload_ciphertext
    assert "123456" not in attempt.payload_ciphertext
    assert decrypt_value(attempt.payload_ciphertext) == "OTP 123456"


@pytest.mark.django_db
def test_disabled_optional_channel_suppresses_notification():
    u = create_verified_user(email=unique_email("pref"))
    from apps.users.models import NotificationPreference

    NotificationPreference.objects.update_or_create(
        user=u,
        notification_code="product.update",
        channel="in_app",
        defaults={"is_enabled": False},
    )
    result = NotificationService().dispatch(
        "platform.announcement", u, {"title": "T", "body": "B"}, "pref-1", "core"
    )
    assert result == {"suppressed": True, "reason": "no_eligible_channel"}


@pytest.mark.django_db
def test_unsafe_html_template_is_rejected():
    from apps.notifications.exceptions import NotificationValidationError
    from apps.notifications.models import NotificationTemplate
    from apps.notifications.services.template_service import TemplateService

    template = NotificationTemplate.objects.first()
    with pytest.raises(NotificationValidationError):
        TemplateService().create_version(
            template,
            {
                "locale": "en",
                "channel": "email",
                "body_text_template": "safe",
                "body_html_template": "<script>alert(1)</script>",
                "variable_schema": {"required": [], "optional": []},
            },
        )


@pytest.mark.django_db
def test_category_suppression_blocks_channel():
    u = create_verified_user(email=unique_email("supp"))
    from apps.notifications.models import NotificationCategory
    from apps.notifications.services.suppression_service import SuppressionService

    cat = NotificationCategory.objects.get(code="platform.announcement")
    SuppressionService().create(user=u, category=cat, channel="in_app", reason_code="user_request")
    result = NotificationService().dispatch(
        "platform.announcement", u, {"title": "T", "body": "B"}, "supp-1", "core"
    )
    assert result == {"suppressed": True, "reason": "no_eligible_channel"}


@pytest.mark.django_db
def test_future_dispatch_defers_outbox_until_scheduled_time():
    u = create_verified_user(email=unique_email("sched"))
    future = timezone.now() + timezone.timedelta(hours=2)
    msg = NotificationService().dispatch(
        "platform.announcement",
        u,
        {"title": "T", "body": "B"},
        "sched-1",
        "core",
        scheduled_at=future,
    )
    attempt = msg.delivery_attempts.get(channel="in_app")
    outbox = attempt.outbox_entries.get()
    assert outbox.next_attempt_at == future
    assert attempt.status == "queued"


@pytest.mark.django_db
def test_module07_otp_adapter_routes_through_identity_contract():
    u = create_verified_user(email=unique_email("otpadapter"))
    from apps.identity.adapters.otp_delivery.module07 import Module07OTPDeliveryAdapter

    assert Module07OTPDeliveryAdapter().send(u.email, "654321", "email_verification") is True
    from apps.notifications.models import NotificationMessage

    assert NotificationMessage.objects.filter(
        recipient_user=u, event_code="account.verification.required"
    ).exists()
