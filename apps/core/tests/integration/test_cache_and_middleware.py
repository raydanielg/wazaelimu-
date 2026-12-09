import pytest
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from apps.core.services import CacheService, MaintenanceService, SettingsService
from apps.core.tests.factories import MaintenanceWindowFactory, PlatformSettingFactory


@pytest.mark.django_db
def test_redis_cache_round_trip_and_namespacing():
    service = CacheService()
    key = service.build_key("integration", "probe", version=1)
    assert service.set(key, {"ok": True}, ttl=30)
    assert cache.get(key) == {"ok": True}
    assert key.startswith("core:integration:v1:")


@pytest.mark.django_db(transaction=True)
def test_public_settings_cache_invalidates_after_commit():
    setting = PlatformSettingFactory(
        key="platform.cache_test", is_public=True, current_value="first"
    )
    service = SettingsService()
    assert service.get_public_settings()[setting.key] == "first"
    service.update_setting(setting.key, "second", expected_version=setting.version)
    assert service.get_public_settings()[setting.key] == "second"


@pytest.mark.django_db
def test_maintenance_middleware_returns_standard_503_and_health_is_exempt():
    window = MaintenanceWindowFactory(status="active", starts_at=timezone.now())
    client = Client()
    response = client.get("/api/v1/core/public/config/")
    assert response.status_code == 503
    payload = response.json()
    assert payload["error"]["code"] == "PLATFORM_MAINTENANCE"
    assert "internal_description" not in str(payload).lower()
    health = client.get("/api/v1/core/health/live/")
    assert health.status_code == 200
    MaintenanceService().deactivate_maintenance(window.id)
