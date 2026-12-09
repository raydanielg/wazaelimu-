import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.access_control.services.authorization_service import AuthorizationService
from apps.access_control.tests.conftest import DummyObject, grant_role

pytestmark = pytest.mark.django_db


def test_default_deny_for_authenticated_user_without_role(rbac_user):
    assert AuthorizationService().has_permission(rbac_user, "content.own_resources.create") is False
    assert AuthorizationService().get_effective_permissions(rbac_user) == []


def test_active_global_role_grants_permission(rbac_user):
    grant_role(rbac_user, "creator")
    assert AuthorizationService().has_permission(rbac_user, "content.own_resources.create") is True


def test_multiple_roles_aggregate_permissions(rbac_user):
    grant_role(rbac_user, "creator")
    grant_role(rbac_user, "student_customer")
    permissions = AuthorizationService().get_effective_permissions(rbac_user)
    assert "content.own_resources.create" in permissions
    assert "library.own.view" in permissions


def test_revoked_expired_suspended_and_pending_assignments_do_not_grant(rbac_user):
    for status in ("revoked", "expired", "suspended", "pending"):
        assignment = grant_role(rbac_user, "creator", status=status)
        assignment.approval_status = "approved"
        assignment.save(update_fields=("approval_status",))
        assert AuthorizationService().has_permission(rbac_user, "content.own_resources.create") is False
        assignment.delete()


def test_future_or_expired_validity_window_does_not_grant(rbac_user):
    assignment = grant_role(rbac_user, "creator")
    assignment.valid_from = timezone.now() - timedelta(hours=2)
    assignment.valid_until = timezone.now() - timedelta(seconds=1)
    assignment.save(update_fields=("valid_from", "valid_until"))
    assert AuthorizationService().has_permission(rbac_user, "content.own_resources.create") is False


def test_inactive_permission_does_not_grant(rbac_user):
    grant_role(rbac_user, "creator")
    from apps.access_control.models import Permission

    permission = Permission.objects.get(code="content.own_resources.create")
    permission.is_active = False
    permission.save(update_fields=("is_active",))
    assert AuthorizationService().has_permission(rbac_user, "content.own_resources.create") is False


def test_inactive_role_does_not_grant(rbac_user):
    assignment = grant_role(rbac_user, "creator")
    assignment.role.is_active = False
    assignment.role.save(update_fields=("is_active",))
    assert AuthorizationService().has_permission(rbac_user, "content.own_resources.create") is False


def test_creator_cannot_approve_own_content(rbac_user):
    grant_role(rbac_user, "creator")
    obj = DummyObject(rbac_user.id)
    service = AuthorizationService()
    assert service.can_access_object(rbac_user, "content.resources.approve", obj) is False


def test_creator_cannot_update_another_creators_private_resource(rbac_user, other_rbac_user):
    grant_role(rbac_user, "creator")
    obj = DummyObject(other_rbac_user.id)
    assert AuthorizationService().can_access_object(rbac_user, "content.own_resources.update", obj) is False


def test_creator_can_update_own_resource(rbac_user):
    grant_role(rbac_user, "creator")
    obj = DummyObject(rbac_user.id)
    assert AuthorizationService().can_access_object(rbac_user, "content.own_resources.update", obj) is True


def test_finance_officer_moderation_separation_conflict(rbac_user):
    grant_role(rbac_user, "finance_officer")
    grant_role(rbac_user, "reviewer_moderator")
    assert AuthorizationService().has_permission(rbac_user, "content.resources.approve") is False


def test_scoped_permission_requires_matching_scope(rbac_user):
    queue_one = uuid.uuid4()
    queue_two = uuid.uuid4()
    grant_role(rbac_user, "reviewer_moderator", "assigned_queue", queue_one)
    service = AuthorizationService()
    assert service.has_scoped_permission(rbac_user, "content.resources.approve", {"type": "assigned_queue", "id": queue_one}) is True
    assert service.has_scoped_permission(rbac_user, "content.resources.approve", {"type": "assigned_queue", "id": queue_two}) is False


def test_missing_scope_does_not_grant_non_global_assignment(rbac_user):
    grant_role(rbac_user, "reviewer_moderator", "assigned_queue", uuid.uuid4())
    assert AuthorizationService().has_permission(rbac_user, "content.resources.approve") is False


def test_explain_decision_is_diagnostic(rbac_user):
    grant_role(rbac_user, "creator")
    explanation = AuthorizationService().explain_authorization_decision(rbac_user, "content.own_resources.create")
    assert explanation["granted"] is True
    assert explanation["matching_assignments"]
