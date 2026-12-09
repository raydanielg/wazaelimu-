import pytest
from django.utils import timezone

from apps.access_control.models import RoleAssignmentApproval, UserRoleAssignment
from apps.access_control.tests.conftest import grant_role
from apps.identity.models import AuthSession
from apps.identity.tests.conftest import auth_client_for, create_verified_user, unique_email

pytestmark = pytest.mark.django_db


def privileged_client(user):
    client, _tokens = auth_client_for(user)
    session = AuthSession.objects.filter(user=user).order_by("-created_at").first()
    session.mfa_verified_at = timezone.now()
    session.save(update_fields=("mfa_verified_at",))
    return client


def test_access_endpoints_require_authentication(api_client):
    response = api_client.get("/api/v1/access/roles/")
    assert response.status_code == 401


def test_authenticated_user_without_authorization_cannot_enumerate_roles(rbac_user):
    client, _ = auth_client_for(rbac_user)
    response = client.get("/api/v1/access/roles/")
    assert response.status_code == 403
    assert response.json()["success"] is False


def test_current_user_access_summary_defaults_to_empty(rbac_user):
    client, _ = auth_client_for(rbac_user)
    response = client.get("/api/v1/access/me/access-summary/")
    assert response.status_code == 200
    assert response.json()["data"]["roles"] == []
    assert response.json()["data"]["permissions"] == []


def test_current_user_permissions_reflect_active_role(rbac_user):
    grant_role(rbac_user, "creator")
    client, _ = auth_client_for(rbac_user)
    response = client.get("/api/v1/access/me/permissions/")
    assert response.status_code == 200
    assert "content.own_resources.create" in response.json()["data"]["permissions"]


def test_current_user_check_permission_does_not_expose_policy(rbac_user):
    grant_role(rbac_user, "creator")
    client, _ = auth_client_for(rbac_user)
    response = client.post("/api/v1/access/me/check-permission/", {"permission_code": "content.own_resources.create"}, format="json")
    assert response.status_code == 200
    assert response.json()["data"]["granted"] is True


def test_super_administrator_can_list_roles_with_mfa_session():
    admin = create_verified_user(email=unique_email("rbac-admin"))
    grant_role(admin, "super_administrator")
    client = privileged_client(admin)
    response = client.get("/api/v1/access/roles/")
    assert response.status_code == 200, response.content
    assert response.json()["meta"]["pagination"]["count"] >= 6


def test_super_administrator_requires_mfa_for_privileged_api_access():
    admin = create_verified_user(email=unique_email("rbac-nomfa"))
    grant_role(admin, "super_administrator")
    client, _ = auth_client_for(admin)
    response = client.get("/api/v1/access/roles/")
    assert response.status_code == 403


def test_create_custom_role_ignores_system_mass_assignment():
    admin = create_verified_user(email=unique_email("rbac-roleadmin"))
    grant_role(admin, "super_administrator")
    client = privileged_client(admin)
    response = client.post(
        "/api/v1/access/roles/",
        {"code": "support_agent", "name": "Support Agent", "is_system": True, "is_privileged": True},
        format="json",
    )
    assert response.status_code == 201, response.content
    assert response.json()["data"]["role_type"] == "custom"
    assert response.json()["data"]["is_system"] is False


def test_permission_registration_endpoint():
    admin = create_verified_user(email=unique_email("rbac-permadmin"))
    grant_role(admin, "super_administrator")
    client = privileged_client(admin)
    response = client.post(
        "/api/v1/access/permissions/register/",
        {"code": "testing.api.view", "name": "View API test", "module_code": "testing", "resource_type": "api", "action": "view"},
        format="json",
    )
    assert response.status_code == 201, response.content
    verify = client.post("/api/v1/access/permissions/verify/", {}, format="json")
    assert verify.status_code == 200
    assert verify.json()["data"]["valid"] is True


def test_privileged_assignment_approval_api_flow():
    requester = create_verified_user(email=unique_email("rbac-requester"))
    approver = create_verified_user(email=unique_email("rbac-approver"))
    target = create_verified_user(email=unique_email("rbac-target"))
    grant_role(requester, "super_administrator")
    grant_role(approver, "super_administrator")
    client = privileged_client(requester)
    response = client.post(
        "/api/v1/access/assignments/",
        {"user_id": str(target.id), "role_code": "administrator", "reason": "operations need"},
        format="json",
    )
    assert response.status_code == 201, response.content
    assignment_id = response.json()["data"]["id"]
    assert response.json()["data"]["status"] == "pending"
    approval = RoleAssignmentApproval.objects.get(assignment_id=assignment_id)

    approver_client = privileged_client(approver)
    approved = approver_client.post(f"/api/v1/access/approvals/{approval.id}/approve/", {"reason": "approved"}, format="json")
    assert approved.status_code == 200, approved.content
    assert UserRoleAssignment.objects.get(id=assignment_id).status == "active"


def test_assignment_detail_idor_is_denied(rbac_user, other_rbac_user):
    assignment = grant_role(other_rbac_user, "creator")
    client, _ = auth_client_for(rbac_user)
    response = client.get(f"/api/v1/access/assignments/{assignment.id}/")
    assert response.status_code == 403


def test_assignment_owner_can_view_own_assignment(rbac_user):
    assignment = grant_role(rbac_user, "creator")
    client, _ = auth_client_for(rbac_user)
    response = client.get(f"/api/v1/access/assignments/{assignment.id}/")
    assert response.status_code == 200


def test_audit_endpoint_requires_audit_permission(rbac_user):
    client, _ = auth_client_for(rbac_user)
    response = client.get("/api/v1/access/audit/")
    assert response.status_code == 403


def test_openapi_schema_contains_access_control_paths(api_client):
    response = api_client.get("/api/schema/")
    assert response.status_code == 200
    content = response.content.decode()
    assert "/api/v1/access/roles/" in content
    assert "/api/v1/access/me/check-permission/" in content
