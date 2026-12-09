import pytest
from django.contrib.auth.models import Permission
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.models import ConfigurationAuditEvent
from apps.core.tests.factories import (
    MaintenanceWindowFactory,
    SettingCategoryFactory,
    UserFactory,
)


@pytest.mark.django_db
def test_anonymous_access_to_administrative_apis_is_rejected_with_401():
    for path in (
        "/api/v1/core/admin/settings/",
        "/api/v1/core/admin/feature-flags/",
        "/api/v1/core/admin/modules/",
        "/api/v1/core/admin/policies/",
        "/api/v1/core/admin/maintenance/",
        "/api/v1/core/admin/configuration/audit/",
        "/api/v1/core/admin/health/",
    ):
        response = APIClient().get(path)
        assert response.status_code == 401, path


@pytest.mark.django_db
def test_authenticated_non_privileged_user_is_forbidden():
    user = UserFactory()
    client = APIClient()
    client.force_authenticate(user)
    response = client.get("/api/v1/core/admin/settings/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_least_privilege_permission_is_enforced_for_non_superuser():
    user = UserFactory(is_staff=True)
    permission = Permission.objects.get(
        codename="view_private_configuration", content_type__app_label="core"
    )
    user.user_permissions.add(permission)
    client = APIClient()
    client.force_authenticate(user)
    assert client.get("/api/v1/core/admin/settings/").status_code == 200
    category = SettingCategoryFactory()
    create = client.post(
        "/api/v1/core/admin/settings/",
        {
            "category": str(category.id),
            "key": "platform.forbidden_test",
            "name": "Forbidden",
            "default_value": "x",
        },
        format="json",
    )
    assert create.status_code == 403


@pytest.mark.django_db
def test_sensitive_values_are_redacted_even_for_administrator():
    user = UserFactory(is_superuser=True, is_staff=True)
    category = SettingCategoryFactory()
    client = APIClient()
    client.force_authenticate(user)
    create = client.post(
        "/api/v1/core/admin/settings/",
        {
            "category": str(category.id),
            "key": "platform.secret_test",
            "name": "Secret reference",
            "default_value": "env:SECRET_REFERENCE",
            "current_value": "env:SECRET_REFERENCE",
            "is_sensitive": True,
        },
        format="json",
    )
    assert create.status_code == 201
    assert create.json()["data"]["current_value"] == {"redacted": True}
    detail = client.get(f"/api/v1/core/admin/settings/{create.json()['data']['id']}/")
    assert "SECRET_REFERENCE" not in str(detail.json())


@pytest.mark.django_db
def test_malicious_json_and_mass_assignment_are_rejected_or_ignored_safely():
    user = UserFactory(is_superuser=True, is_staff=True)
    category = SettingCategoryFactory()
    client = APIClient()
    client.force_authenticate(user)
    response = client.post(
        "/api/v1/core/admin/settings/",
        {
            "category": str(category.id),
            "key": "platform.safe_json",
            "name": "Safe JSON",
            "data_type": "json",
            "default_value": {"__import__": "os", "nested": {"eval": "1+1"}},
            "current_value": {"__import__": "os"},
            "version": 99,
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["data"]["version"] == 1


@pytest.mark.django_db
def test_header_based_maintenance_bypass_is_not_trusted():
    MaintenanceWindowFactory(status="active", starts_at=timezone.now())
    client = APIClient()
    response = client.get(
        "/api/v1/core/public/config/", HTTP_X_MAINTENANCE_BYPASS="true", HTTP_X_ADMIN="true"
    )
    assert response.status_code == 503


@pytest.mark.django_db
def test_configuration_audit_api_is_read_only_and_append_only_model_rejects_tampering():
    user = UserFactory(is_superuser=True, is_staff=True)
    client = APIClient()
    client.force_authenticate(user)
    event = ConfigurationAuditEvent.objects.create(
        action="test.event", object_type="test", object_id="1", actor=user
    )
    assert client.post(
        "/api/v1/core/admin/configuration/audit/", {}, format="json"
    ).status_code in (403, 405)
    event.safe_metadata = {"tampered": True}
    with pytest.raises(ValueError):
        event.save()


@pytest.mark.django_db
def test_private_targeting_rules_not_exposed_by_public_features():
    from apps.core.tests.factories import FeatureFlagFactory

    FeatureFlagFactory(
        key="public-flag-security",
        is_public=True,
        is_enabled=True,
        targeting_rules={"user_ids": ["private-user"]},
    )
    response = APIClient().get("/api/v1/core/public/features/")
    assert response.status_code == 200
    assert "private-user" not in str(response.json())
