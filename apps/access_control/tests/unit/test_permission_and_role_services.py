import pytest

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.catalog import SYSTEM_ROLES
from apps.access_control.exceptions import AccessControlConflictError, PermissionDeniedError
from apps.access_control.models import Permission, Role, RolePermission
from apps.access_control.services.permission_service import PermissionService
from apps.access_control.services.role_service import RoleService
from apps.access_control.tests.conftest import grant_role

pytestmark = pytest.mark.django_db


def test_bootstrap_seeds_system_roles_and_permissions():
    assert Permission.objects.count() >= 69
    assert Role.objects.filter(is_system=True).count() == 6
    assert {role.code for role in Role.objects.filter(is_system=True)} == {item["code"] for item in SYSTEM_ROLES}
    assert RolePermission.objects.count() > 150


def test_bootstrap_is_idempotent():
    before = (Permission.objects.count(), Role.objects.count(), RolePermission.objects.count())
    result = bootstrap_rbac()
    after = (Permission.objects.count(), Role.objects.count(), RolePermission.objects.count())
    assert before == after
    assert result["permissions"] == 0 and result["roles"] == 0


def test_permission_registration_is_idempotent_and_validated():
    service = PermissionService()
    data = {
        "code": "testing.widgets.view", "name": "View widgets", "module_code": "testing",
        "resource_type": "widgets", "action": "view",
    }
    first = service.register_permission(data)
    second = service.register_permission(data)
    assert first.id == second.id
    assert Permission.objects.filter(code=data["code"]).count() == 1


def test_system_permission_cannot_be_deactivated():
    permission = Permission.objects.get(code="access.roles.view")
    with pytest.raises(AccessControlConflictError):
        PermissionService().deactivate_permission(permission)


def test_custom_role_creation_and_versioning(rbac_user, privileged_context):
    grant_role(rbac_user, "super_administrator")
    role = RoleService().create_role({"code": "support_lead", "name": "Support Lead"}, rbac_user, context=privileged_context)
    original_version = role.version
    RoleService().update_role(role, {"description": "Updated"}, rbac_user, "test", privileged_context)
    role.refresh_from_db()
    assert role.version == original_version + 1
    assert role.revisions.count() >= 2


def test_system_role_cannot_be_cloned(rbac_user, privileged_context):
    grant_role(rbac_user, "super_administrator")
    with pytest.raises(PermissionDeniedError):
        RoleService().clone_role(Role.objects.get(code="administrator"), "admin_copy", "Admin copy", rbac_user, privileged_context)


def test_custom_role_cannot_receive_privileged_grant_permission(rbac_user, privileged_context):
    grant_role(rbac_user, "super_administrator")
    role = RoleService().create_role({"code": "operations_custom", "name": "Operations"}, rbac_user, context=privileged_context)
    with pytest.raises(PermissionDeniedError):
        RoleService().assign_permissions(role, ["access.privileged_roles.assign"], rbac_user, privileged_context)


def test_dangerous_combinations_are_detected(rbac_user, privileged_context):
    grant_role(rbac_user, "super_administrator")
    role = RoleService().create_role({"code": "conflicted_custom", "name": "Conflicted"}, rbac_user, context=privileged_context)
    RoleService().assign_permissions(role, ["content.own_resources.create", "content.resources.approve"], rbac_user, privileged_context)
    assert "creator_self_approval_risk" in RoleService().detect_dangerous_combinations(role)


def test_permission_registration_does_not_overwrite_existing_configuration():
    service = PermissionService()
    data = {
        "code": "testing.merge.view", "name": "Merge test", "module_code": "testing",
        "resource_type": "merge", "action": "view", "description": "approved configuration",
    }
    service.register_permission(data)
    service.register_permission({**data, "description": "unexpected overwrite"})
    assert Permission.objects.get(code=data["code"]).description == "approved configuration"


def test_bootstrap_merge_repairs_baseline_explicitly():
    permission = Permission.objects.get(code="content.resources.approve")
    permission.description = "drift"
    permission.save(update_fields=("description",))
    bootstrap_rbac()
    permission.refresh_from_db()
    assert permission.description == permission.name
