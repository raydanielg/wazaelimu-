import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.models import ConfigurationAuditEvent, SettingRevision
from apps.core.tests.factories import (
    ModuleRegistryFactory,
    PlatformSettingFactory,
    SettingCategoryFactory,
    UserFactory,
)


@pytest.fixture
def admin_user(db):
    return UserFactory(is_staff=True, is_superuser=True)


@pytest.fixture
def admin_client(admin_user):
    client = APIClient()
    client.force_authenticate(admin_user)
    return client


@pytest.mark.django_db
def test_public_config_returns_only_public_non_sensitive_settings():
    PlatformSettingFactory(key="platform.public_test", current_value="public", is_public=True)
    PlatformSettingFactory(key="platform.private_test", current_value="private", is_public=False)
    PlatformSettingFactory(
        key="platform.sensitive_test", current_value="env:SECRET", is_public=True, is_sensitive=True
    )
    response = APIClient().get("/api/v1/core/public/config/")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["platform.public_test"] == "public"
    assert "platform.private_test" not in data
    assert "platform.sensitive_test" not in data
    assert response.json()["meta"]["correlation_id"]


@pytest.mark.django_db
def test_admin_settings_crud_history_and_rollback(admin_client):
    category = SettingCategoryFactory()
    create_response = admin_client.post(
        "/api/v1/core/admin/settings/",
        {
            "category": str(category.id),
            "key": "platform.api_test",
            "name": "API test",
            "data_type": "string",
            "default_value": "one",
            "current_value": "one",
        },
        format="json",
    )
    assert create_response.status_code == 201
    setting_id = create_response.json()["data"]["id"]

    update_response = admin_client.patch(
        f"/api/v1/core/admin/settings/{setting_id}/",
        {"value": "two", "expected_version": 1, "reason": "api test"},
        format="json",
    )
    assert update_response.status_code == 200
    assert update_response.json()["data"]["version"] == 2

    conflict_response = admin_client.patch(
        f"/api/v1/core/admin/settings/{setting_id}/",
        {"value": "three", "expected_version": 1},
        format="json",
    )
    assert conflict_response.status_code == 409
    assert conflict_response.json()["error"]["code"] == "SETTING_VERSION_CONFLICT"

    history_response = admin_client.get(f"/api/v1/core/admin/settings/{setting_id}/history/")
    assert history_response.status_code == 200
    assert len(history_response.json()["data"]) == 2

    rollback_response = admin_client.post(
        f"/api/v1/core/admin/settings/{setting_id}/rollback/",
        {"version": 1, "reason": "restore"},
        format="json",
    )
    assert rollback_response.status_code == 200
    assert rollback_response.json()["data"]["current_value"] == "one"
    assert SettingRevision.objects.filter(setting_id=setting_id).count() == 3
    assert ConfigurationAuditEvent.objects.filter(action="setting.updated").exists()


@pytest.mark.django_db
def test_settings_pagination_filtering_and_validation_errors(admin_client):
    category = SettingCategoryFactory(slug="filter-category")
    PlatformSettingFactory.create_batch(3, category=category)
    response = admin_client.get(
        "/api/v1/core/admin/settings/?page_size=2&category__slug=filter-category"
    )
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["data"]) == 2
    assert payload["meta"]["pagination"]["count"] == 3

    invalid = admin_client.patch(
        f"/api/v1/core/admin/settings/{response.json()['data'][0]['id']}/",
        {"value": "x"},
        format="json",
    )
    assert invalid.status_code == 400
    assert invalid.json()["success"] is False


@pytest.mark.django_db
def test_feature_flag_admin_operations_and_evaluation(admin_client):
    create = admin_client.post(
        "/api/v1/core/admin/feature-flags/",
        {
            "name": "Checkout",
            "key": "checkout-test",
            "is_enabled": True,
            "rollout_percentage": 0,
            "targeting_rules": {"user_ids": ["u1"]},
        },
        format="json",
    )
    assert create.status_code == 201
    flag_id = create.json()["data"]["id"]
    evaluation = admin_client.post(
        f"/api/v1/core/admin/feature-flags/{flag_id}/evaluate/",
        {"context": {"user_id": "u1"}},
        format="json",
    )
    assert evaluation.status_code == 200
    assert evaluation.json()["data"]["enabled"] is True
    disable = admin_client.post(f"/api/v1/core/admin/feature-flags/{flag_id}/disable/")
    assert disable.status_code == 200
    assert disable.json()["data"]["is_enabled"] is False


@pytest.mark.django_db
def test_module_registry_dependency_health_and_disable_protection(admin_client):
    dependency = ModuleRegistryFactory(
        code="api-dep", is_enabled=True, installation_status="installed"
    )
    dependent = ModuleRegistryFactory(
        code="api-dependent", is_enabled=True, installation_status="installed"
    )
    from apps.core.models import ModuleDependency

    ModuleDependency.objects.create(module=dependent, depends_on=dependency)
    tree = admin_client.get(f"/api/v1/core/admin/modules/{dependent.code}/dependencies/")
    assert tree.status_code == 200
    assert tree.json()["data"]["tree"]["dependencies"][0]["code"] == dependency.code
    disable = admin_client.post(f"/api/v1/core/admin/modules/{dependency.code}/disable/")
    assert disable.status_code == 409


@pytest.mark.django_db
def test_policy_update_and_history_api(admin_client):
    create = admin_client.post(
        "/api/v1/core/admin/policies/",
        {
            "key": "platform.api-policy",
            "name": "API policy",
            "policy_type": "platform_availability",
            "configuration": {"public_catalogue": True},
        },
        format="json",
    )
    assert create.status_code in (200, 201)
    policy_id = create.json()["data"]["id"]
    update = admin_client.patch(
        f"/api/v1/core/admin/policies/{policy_id}/",
        {"configuration": {"public_catalogue": False}},
        format="json",
    )
    assert update.status_code == 200
    history = admin_client.get(f"/api/v1/core/admin/policies/{policy_id}/history/")
    assert history.status_code == 200
    assert len(history.json()["data"]) >= 2


@pytest.mark.django_db(transaction=True)
def test_maintenance_api_activation_and_public_response(admin_client):
    start = timezone.now().isoformat()
    create = admin_client.post(
        "/api/v1/core/admin/maintenance/",
        {
            "title": "Upgrade",
            "reason": "Database",
            "starts_at": start,
            "affected_scopes": ["global"],
            "public_message": "Maintenance in progress.",
        },
        format="json",
    )
    assert create.status_code == 201
    maintenance_id = create.json()["data"]["id"]
    activate = admin_client.post(f"/api/v1/core/admin/maintenance/{maintenance_id}/activate/")
    assert activate.status_code == 200
    public = APIClient().get("/api/v1/core/public/maintenance/")
    assert public.status_code == 200
    assert public.json()["data"]["status"] == "active"
    deactivate = admin_client.post(f"/api/v1/core/admin/maintenance/{maintenance_id}/deactivate/")
    assert deactivate.status_code == 200


@pytest.mark.django_db
def test_openapi_schema_contains_expected_core_paths(admin_client):
    response = admin_client.get("/api/schema/?format=json")
    assert response.status_code == 200
    payload = response.json()
    assert "/api/v1/core/public/config/" in payload["paths"]
    assert "/api/v1/core/admin/settings/" in payload["paths"]
    assert payload["info"]["title"] == "Waza Elimu API"
