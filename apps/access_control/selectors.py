from apps.access_control.models import (
    AuthorizationAuditEvent,
    Permission,
    Role,
    RoleAssignmentApproval,
    UserRoleAssignment,
)


def role_list_queryset():
    return Role.objects.prefetch_related("role_permissions__permission")


def permission_list_queryset():
    return Permission.objects.all()


def assignment_list_queryset():
    return UserRoleAssignment.objects.select_related("user", "role", "assigned_by", "revoked_by")


def approval_list_queryset():
    return RoleAssignmentApproval.objects.select_related("assignment", "assignment__user", "assignment__role", "requested_by", "reviewed_by")


def audit_list_queryset():
    return AuthorizationAuditEvent.objects.select_related("actor", "target_user", "role", "permission")
