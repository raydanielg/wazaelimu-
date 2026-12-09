import pytest

from apps.organizations.services.hierarchy_service import HierarchyService
from apps.organizations.tasks.maintenance_tasks import (
    expire_organization_invitations,
    rebuild_organization_permission_caches,
    validate_organization_hierarchy_integrity,
)


@pytest.mark.django_db
def test_module06_maintenance_tasks_execute(approved_institution):
    invitations = expire_organization_invitations()
    assert "organization_invitations_expired" in invitations
    assert rebuild_organization_permission_caches()["users_invalidated"] >= 1
    assert validate_organization_hierarchy_integrity()["valid"] is True
    assert HierarchyService().integrity_report()["valid"] is True
