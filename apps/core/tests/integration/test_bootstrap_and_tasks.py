import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction

from apps.core.models import (
    FeatureFlag,
    ModuleRegistry,
    PlatformPolicy,
    PlatformSetting,
    SettingCategory,
)
from apps.core.services import MaintenanceService
from apps.core.tasks import (
    activate_due_maintenance_task,
    configuration_integrity_check_task,
    expire_maintenance_windows_task,
)
from apps.core.tests.factories import MaintenanceWindowFactory, PlatformSettingFactory


@pytest.mark.django_db
def test_bootstrap_core_is_idempotent_and_preserves_existing_values():
    call_command("bootstrap_core")
    setting = PlatformSetting.objects.get(key="platform.name")
    original_id = setting.id
    setting.current_value = "Custom Waza"
    setting.save(update_fields=("current_value",))
    call_command("bootstrap_core")
    setting.refresh_from_db()
    assert setting.id == original_id
    assert setting.current_value == "Custom Waza"
    assert SettingCategory.objects.filter(is_system=True).count() == 11
    assert ModuleRegistry.objects.filter(code="core", installation_status="installed").exists()
    assert PlatformPolicy.objects.count() >= 4
    assert FeatureFlag.objects.count() >= 3


@pytest.mark.django_db
def test_verify_core_returns_success_for_bootstrapped_system():
    call_command("bootstrap_core")
    call_command("verify_core")


@pytest.mark.django_db
def test_unique_setting_key_database_constraint():
    setting = PlatformSettingFactory(key="database.unique_test")
    with pytest.raises(IntegrityError), transaction.atomic():
        PlatformSettingFactory(key=setting.key, category=setting.category)


@pytest.mark.django_db
def test_append_only_revision_cannot_be_updated_or_deleted():
    setting = PlatformSettingFactory()

    revision = setting.revisions.get(version=1)
    with pytest.raises(ValueError):
        revision.new_value = "tampered"
        revision.save()
    with pytest.raises(ValueError):
        revision.delete()


@pytest.mark.django_db
def test_celery_tasks_are_idempotent_and_eager():
    window = MaintenanceWindowFactory()
    assert activate_due_maintenance_task.run() == 1
    assert activate_due_maintenance_task.run() == 0
    assert expire_maintenance_windows_task.run() == 0
    result = configuration_integrity_check_task.run()
    assert "modules_checked" in result
    MaintenanceService().deactivate_maintenance(window.id)
