import pytest

from apps.access_control.exceptions import (
    AccessControlValidationError,
    ApprovalError,
    PermissionDeniedError,
    PrivilegedRoleError,
)
from apps.access_control.models import Role, RoleAssignmentApproval
from apps.access_control.services.approval_service import ApprovalService
from apps.access_control.services.authorization_service import AuthorizationService
from apps.access_control.services.role_assignment_service import RoleAssignmentService
from apps.access_control.tests.conftest import grant_role

pytestmark = pytest.mark.django_db


def superadmin_user(user):
    return grant_role(user, "super_administrator")


def test_privileged_assignment_requires_super_administrator_permission(rbac_user, other_rbac_user, privileged_context):
    grant_role(rbac_user, "administrator")
    role = Role.objects.get(code="reviewer_moderator")
    with pytest.raises(PrivilegedRoleError):
        RoleAssignmentService().assign_role(rbac_user, other_rbac_user, role, context=privileged_context)


def test_privileged_self_assignment_is_denied_even_for_super_administrator(rbac_user, privileged_context):
    superadmin_user(rbac_user)
    role = Role.objects.get(code="administrator")
    with pytest.raises(PrivilegedRoleError):
        RoleAssignmentService().assign_role(rbac_user, rbac_user, role, context=privileged_context)


def test_privileged_assignment_is_pending_until_independent_approval(rbac_user, other_rbac_user, privileged_context):
    requester = rbac_user
    approver = other_rbac_user
    superadmin_user(requester)
    superadmin_user(approver)
    target = type(requester).objects.create_user(username="target-user", email="target-user@example.com", password="x", account_status="active", is_verified=True)
    role = Role.objects.get(code="administrator")
    assignment = RoleAssignmentService().assign_role(requester, target, role, reason="needed", context=privileged_context)
    assert assignment.status == "pending"
    assert RoleAssignmentApproval.objects.filter(assignment=assignment, decision="pending").exists()

    with pytest.raises(ApprovalError):
        ApprovalService().approve(requester, assignment.approval, context=privileged_context)

    result = ApprovalService().approve(approver, assignment.approval, context=privileged_context)
    assert result.status == "active"
    assert AuthorizationService().has_permission(target, "users.users.manage", privileged_context) is True


def test_unprivileged_actor_cannot_approve_assignment(rbac_user, other_rbac_user, privileged_context):
    requester = rbac_user
    superadmin_user(requester)
    target = type(requester).objects.create_user(username="approval-target", email="approval-target@example.com", password="x", account_status="active", is_verified=True)
    assignment = RoleAssignmentService().assign_role(requester, target, Role.objects.get(code="finance_officer"), context=privileged_context)
    with pytest.raises(PermissionDeniedError):
        ApprovalService().approve(other_rbac_user, assignment.approval, context=privileged_context)


def test_revocation_invalidates_permission_access(rbac_user, other_rbac_user, privileged_context, django_capture_on_commit_callbacks):
    superadmin_user(rbac_user)
    assignment = grant_role(other_rbac_user, "creator")
    service = AuthorizationService()
    assert service.has_permission(other_rbac_user, "content.own_resources.create") is True
    with django_capture_on_commit_callbacks(execute=True):
        RoleAssignmentService().revoke_assignment(rbac_user, assignment, "test revocation", privileged_context)
    assert service.has_permission(other_rbac_user, "content.own_resources.create") is False


def test_non_privileged_role_assignment_requires_assignment_permission(rbac_user, other_rbac_user, privileged_context):
    with pytest.raises(PermissionDeniedError):
        RoleAssignmentService().assign_role(rbac_user, other_rbac_user, Role.objects.get(code="creator"), context=privileged_context)


def test_inactive_target_cannot_receive_role(rbac_user, other_rbac_user, privileged_context):
    superadmin_user(rbac_user)
    other_rbac_user.account_status = "suspended"
    other_rbac_user.save(update_fields=("account_status",))
    with pytest.raises(AccessControlValidationError):
        RoleAssignmentService().assign_role(rbac_user, other_rbac_user, Role.objects.get(code="creator"), context=privileged_context)


def test_expired_assignment_cannot_be_restored(rbac_user, other_rbac_user, privileged_context):
    from datetime import timedelta

    from django.utils import timezone

    superadmin_user(rbac_user)
    assignment = grant_role(other_rbac_user, "creator", status="suspended")
    assignment.valid_from = timezone.now() - timedelta(days=2)
    assignment.valid_until = timezone.now() - timedelta(days=1)
    assignment.save(update_fields=("valid_from", "valid_until"))
    with pytest.raises(AccessControlValidationError):
        RoleAssignmentService().restore_assignment(rbac_user, assignment, privileged_context)


def test_unique_active_assignment_database_constraint(rbac_user):
    from django.db import IntegrityError

    grant_role(rbac_user, "creator")
    with pytest.raises(IntegrityError):
        grant_role(rbac_user, "creator")


def test_non_global_scope_assignment_fails_closed_without_authoritative_resolver(rbac_user, other_rbac_user, privileged_context):
    import uuid

    from apps.access_control.exceptions import AccessControlValidationError

    superadmin_user(rbac_user)
    with pytest.raises(AccessControlValidationError):
        RoleAssignmentService().assign_role(
            rbac_user,
            other_rbac_user,
            Role.objects.get(code="reviewer_moderator"),
            scope_type="assigned_queue",
            scope_id=uuid.uuid4(),
            context=privileged_context,
        )


def test_sensitive_authorization_denial_is_audited(rbac_user):
    from apps.access_control.models import AuthorizationAuditEvent

    assert AuthorizationService().has_permission(rbac_user, "access.privileged_roles.assign") is False
    assert AuthorizationAuditEvent.objects.filter(
        actor=rbac_user,
        permission__code="access.privileged_roles.assign",
        action="authorization.denied_sensitive",
        result="denied",
    ).exists()


def test_privileged_role_requires_mfa_context(rbac_user, privileged_context):
    superadmin_user(rbac_user)
    service = AuthorizationService()
    assert service.has_permission(rbac_user, "access.roles.list") is False
    assert service.has_permission(rbac_user, "access.roles.list", privileged_context) is True


def test_recent_authentication_window_is_enforced(rbac_user, privileged_context):
    from datetime import timedelta
    from types import SimpleNamespace

    from django.utils import timezone

    superadmin_user(rbac_user)
    stale = SimpleNamespace(auth_session=SimpleNamespace(mfa_verified_at=timezone.now(), created_at=timezone.now() - timedelta(minutes=31)))
    assert AuthorizationService().has_permission(rbac_user, "access.roles.list", stale) is False
    assert AuthorizationService().has_permission(rbac_user, "access.roles.list", privileged_context) is True


def test_expired_approval_cannot_be_approved(rbac_user, other_rbac_user, privileged_context):
    from datetime import timedelta

    from django.utils import timezone

    requester = rbac_user
    approver = other_rbac_user
    superadmin_user(requester)
    superadmin_user(approver)
    target = type(requester).objects.create_user(username="expired-target", email="expired-target@example.com", password="x", account_status="active", is_verified=True)
    assignment = RoleAssignmentService().assign_role(requester, target, Role.objects.get(code="finance_officer"), context=privileged_context)
    approval = assignment.approval
    approval.expires_at = timezone.now() - timedelta(seconds=1)
    approval.save(update_fields=("expires_at",))
    with pytest.raises(ApprovalError):
        ApprovalService().approve(approver, approval, context=privileged_context)
