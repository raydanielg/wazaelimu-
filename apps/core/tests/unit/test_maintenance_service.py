from datetime import timedelta

import pytest
from django.utils import timezone

from apps.core.exceptions import MaintenanceStateError
from apps.core.services import MaintenanceService
from apps.core.tests.factories import MaintenanceWindowFactory


@pytest.mark.django_db
def test_schedule_maintenance_validates_time_window():
    now = timezone.now()
    with pytest.raises(MaintenanceStateError):
        MaintenanceService().schedule_maintenance(
            {
                "title": "Bad",
                "reason": "test",
                "starts_at": now,
                "expected_ends_at": now - timedelta(minutes=1),
            }
        )


@pytest.mark.django_db
def test_activation_and_deactivation_are_controlled_transitions():
    window = MaintenanceWindowFactory()
    service = MaintenanceService()
    active = service.activate_maintenance(window.id)
    assert active.status == "active"
    with pytest.raises(MaintenanceStateError):
        service.activate_maintenance(window.id)
    completed = service.deactivate_maintenance(window.id)
    assert completed.status == "completed"
    assert completed.actual_ended_at is not None


@pytest.mark.django_db
def test_only_one_active_global_window_is_allowed():
    first = MaintenanceWindowFactory()
    second = MaintenanceWindowFactory()
    service = MaintenanceService()
    service.activate_maintenance(first.id)
    with pytest.raises(MaintenanceStateError):
        service.activate_maintenance(second.id)


@pytest.mark.django_db
def test_expired_windows_do_not_remain_active():
    window = MaintenanceWindowFactory(
        starts_at=timezone.now() - timedelta(hours=2),
        expected_ends_at=timezone.now() - timedelta(hours=1),
        status="active",
    )
    assert MaintenanceService().expire_maintenance_windows() == 1
    window.refresh_from_db()
    assert window.status == "expired"
