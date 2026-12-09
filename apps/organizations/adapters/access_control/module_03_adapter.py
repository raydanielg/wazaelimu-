from apps.access_control.models import Role, UserRoleAssignment
from apps.access_control.services.authorization_service import AuthorizationService
from apps.access_control.services.role_assignment_service import RoleAssignmentService
from apps.organizations.exceptions import OrganizationIntegrationUnavailable

from .base import AccessControlAdapter


class Module03AccessControlAdapter(AccessControlAdapter):
    def has_permission(self, user, permission, context=None):
        return AuthorizationService().has_permission(user, permission, context)

    def has_scoped_permission(self, user, permission, scope_type, scope_id, context=None):
        return AuthorizationService().has_scoped_permission(
            user, permission, {"type": scope_type, "id": str(scope_id)}, context
        )

    def assign_scoped_role(
        self, user, role_code, scope_type, scope_id, reason="", system_source="module06"
    ):
        role = Role.objects.filter(code=role_code, is_active=True, is_assignable=True).first()
        if role is None:
            raise OrganizationIntegrationUnavailable(
                "Required scoped role template is unavailable; run bootstrap_organizations.",
                details={"role": role_code},
            )
        return RoleAssignmentService().assign_role_as_system(
            user,
            role,
            scope_type=scope_type,
            scope_id=scope_id,
            reason=reason,
            system_source=system_source,
        )

    def revoke_assignment(self, assignment_id, reason="", system_source="module06"):
        if not assignment_id:
            return None
        assignment = UserRoleAssignment.objects.filter(
            id=assignment_id, status__in=("active", "suspended", "pending")
        ).first()
        if assignment is None:
            return None
        return RoleAssignmentService().revoke_assignment_as_system(
            assignment,
            reason=reason,
            system_source=system_source,
        )
