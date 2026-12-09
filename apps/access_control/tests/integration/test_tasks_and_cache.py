from datetime import timedelta

import pytest
from django.utils import timezone

from apps.access_control.services.authorization_service import AuthorizationService
from apps.access_control.tasks.assignment_expiry import expire_role_assignments_task
from apps.access_control.tasks.permission_cache import permission_cache_health_task
from apps.access_control.tasks.security_tasks import authorization_integrity_report_task
from apps.access_control.tests.conftest import grant_role

pytestmark = pytest.mark.django_db


def test_expire_assignment_task_marks_assignment_expired_and_invalidates(rbac_user, django_capture_on_commit_callbacks):
    assignment = grant_role(rbac_user, "creator")
    assert AuthorizationService().has_permission(rbac_user, "content.own_resources.create") is True
    assignment.valid_from = timezone.now() - timedelta(days=2)
    assignment.valid_until = timezone.now() - timedelta(seconds=1)
    assignment.save(update_fields=("valid_from", "valid_until"))
    with django_capture_on_commit_callbacks(execute=True):
        result = expire_role_assignments_task.run()
    assignment.refresh_from_db()
    assert result["expired_assignments"] == 1
    assert assignment.status == "expired"
    assert AuthorizationService().has_permission(rbac_user, "content.own_resources.create") is False


def test_cache_health_and_integrity_tasks():
    assert permission_cache_health_task.run()["cache_healthy"] is True
    assert authorization_integrity_report_task()["valid"] is True
