import pytest
from rest_framework.test import APIClient

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.identity.tests.conftest import create_verified_user, unique_email
from apps.notifications.bootstrap import bootstrap_notifications
from apps.notifications.models import NotificationMessage
from apps.notifications.services.notification_service import NotificationService


@pytest.fixture(autouse=True)
def boot(db):
    bootstrap_rbac()
    bootstrap_notifications()


@pytest.mark.django_db
def test_dispatch_idempotent_and_inbox():
    u = create_verified_user(email=unique_email("notify"))
    grant_role(u, "student_customer")
    s = NotificationService()
    a = s.dispatch("platform.announcement", u, {"title": "Hi", "body": "Body"}, "same", "core")
    b = s.dispatch("platform.announcement", u, {"title": "Hi", "body": "Body"}, "same", "core")
    assert a.id == b.id
    assert NotificationMessage.objects.filter(recipient_user=u).count() == 1
    assert a.title_snapshot


@pytest.mark.django_db
def test_inbox_owner_and_unread_count():
    u = create_verified_user(email=unique_email("notify"))
    grant_role(u, "student_customer")
    NotificationService().dispatch(
        "platform.announcement", u, {"title": "Hi", "body": "Body"}, "x", "core"
    )
    c = APIClient()
    c.force_authenticate(u)
    r = c.get("/api/v1/notifications/inbox/unread-count/")
    assert r.status_code == 200 and r.json()["data"]["unread_count"] == 1
    r = c.get("/api/v1/notifications/inbox/")
    assert len(r.json().get("results", r.json().get("data", []))) == 1


@pytest.mark.django_db
def test_device_token_not_exposed():
    u = create_verified_user(email=unique_email("device"))
    grant_role(u, "student_customer")
    c = APIClient()
    c.force_authenticate(u)
    r = c.post(
        "/api/v1/notifications/devices/register/",
        {"platform": "android", "device_token": "abcdefgh12345"},
        format="json",
    )
    assert r.status_code == 201
    assert "token" not in str(r.json()).lower()
