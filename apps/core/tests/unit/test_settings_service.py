import pytest

from apps.core.exceptions import SettingValidationError, SettingVersionConflictError
from apps.core.models import PlatformSetting, SettingRevision
from apps.core.services import SettingsService
from apps.core.tests.factories import PlatformSettingFactory, SettingCategoryFactory


@pytest.mark.django_db
def test_create_setting_validates_and_creates_initial_revision():
    category = SettingCategoryFactory()
    setting = SettingsService().create_setting(
        {
            "category": category,
            "key": "platform.test_setting",
            "name": "Test setting",
            "data_type": "integer",
            "default_value": 1,
            "current_value": 2,
            "validation_schema": {"minimum": 1},
        }
    )
    assert setting.version == 1
    assert SettingRevision.objects.get(setting=setting, version=1).new_value == 2


@pytest.mark.django_db
def test_update_setting_requires_expected_version_and_increments_atomically():
    setting = PlatformSettingFactory(
        data_type="integer", default_value=1, current_value=1, validation_schema={"minimum": 0}
    )
    service = SettingsService()
    with pytest.raises(SettingVersionConflictError):
        service.update_setting(setting.key, 2, expected_version=999)
    updated = service.update_setting(setting.key, 2, expected_version=1, reason="tested")
    assert updated.version == 2
    revision = SettingRevision.objects.get(setting=setting, version=2)
    assert revision.previous_value == 1
    assert revision.new_value == 2


@pytest.mark.django_db
def test_update_setting_rejects_invalid_type_and_schema():
    setting = PlatformSettingFactory(
        data_type="integer", default_value=1, current_value=1, validation_schema={"maximum": 3}
    )
    with pytest.raises(SettingValidationError):
        SettingsService().update_setting(setting.key, 99, expected_version=setting.version)
    setting.refresh_from_db()
    assert setting.current_value == 1


@pytest.mark.django_db
def test_sensitive_settings_are_redacted_in_revision_history():
    category = SettingCategoryFactory()
    setting = SettingsService().create_setting(
        {
            "category": category,
            "key": "platform.secret_reference",
            "name": "Secret reference",
            "data_type": "string",
            "default_value": "env:EXAMPLE_SECRET",
            "current_value": "env:EXAMPLE_SECRET",
            "is_sensitive": True,
        }
    )
    revision = setting.revisions.get(version=1)
    assert revision.new_value["redacted"] is True
    assert "EXAMPLE_SECRET" not in str(revision.new_value)


@pytest.mark.django_db
def test_sensitive_setting_rejects_raw_secret_values():
    category = SettingCategoryFactory()
    with pytest.raises(SettingValidationError):
        SettingsService().create_setting(
            {
                "category": category,
                "key": "platform.raw_secret",
                "name": "Raw secret",
                "default_value": "actual-secret-value",
                "is_sensitive": True,
            }
        )


@pytest.mark.django_db
def test_rollback_creates_new_revision_without_deleting_history():
    setting = PlatformSettingFactory(default_value="one", current_value="one")
    service = SettingsService()
    service.update_setting(setting.key, "two", expected_version=1, reason="change")
    rolled_back = service.rollback_setting(setting.key, 1, reason="restore")
    assert rolled_back.current_value == "one"
    assert rolled_back.version == 3
    assert setting.revisions.count() == 3


@pytest.mark.django_db(transaction=True)
def test_setting_cache_is_used_and_invalidated_after_update():
    setting = PlatformSettingFactory(current_value="cached")
    service = SettingsService()
    assert service.get_setting(setting.key) == "cached"
    PlatformSetting.objects.filter(pk=setting.pk).update(current_value="stale-database-value")
    assert service.get_setting(setting.key) == "cached"
    service.update_setting(setting.key, "fresh", expected_version=setting.version)
    assert service.get_setting(setting.key) == "fresh"
