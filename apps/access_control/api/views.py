from django.db.models import Count
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access_control.api.serializers import (
    ApprovalSerializer,
    AssignmentCreateSerializer,
    AuthorizationAuditSerializer,
    CheckPermissionSerializer,
    CloneRoleSerializer,
    PermissionRegisterSerializer,
    PermissionSerializer,
    ReasonSerializer,
    RolePermissionSerializer,
    RolePermissionWriteSerializer,
    RoleRevisionSerializer,
    RoleSerializer,
    RoleUpdateSerializer,
    RoleWriteSerializer,
    ScopeDefinitionSerializer,
    ScopeRegisterSerializer,
    UserRoleAssignmentSerializer,
)
from apps.access_control.exceptions import AccessControlNotFoundError, PermissionDeniedError
from apps.access_control.models import (
    AuthorizationAuditEvent,
    Permission,
    Role,
    RoleAssignmentApproval,
    ScopeDefinition,
    UserRoleAssignment,
)
from apps.access_control.services.approval_service import ApprovalService
from apps.access_control.services.authorization_service import AuthorizationService
from apps.access_control.services.permission_service import PermissionService
from apps.access_control.services.role_assignment_service import RoleAssignmentService
from apps.access_control.services.role_service import RoleService
from apps.access_control.services.scope_service import ScopeService
from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.identity.models import User


def require(request, permission_code):
    if not AuthorizationService().has_permission(request.user, permission_code, request):
        raise PermissionDeniedError()


def paginate(request, queryset, serializer_class):
    paginator = StandardResultsPagination()
    page = paginator.paginate_queryset(queryset, request)
    return paginator.get_paginated_response(serializer_class(page, many=True).data)


def get_or_404(model, object_id):
    obj = model.objects.filter(pk=object_id).first()
    if obj is None:
        raise AccessControlNotFoundError("Requested access-control resource was not found.")
    return obj


class BaseAccessView(APIView):
    permission_classes = (IsAuthenticated,)


@extend_schema(tags=["Permissions"])
class PermissionListView(BaseAccessView):
    serializer_class = PermissionSerializer
    def get(self, request):
        require(request, "access.permissions.list")
        queryset = Permission.objects.all().order_by("code")
        module = request.query_params.get("module")
        active = request.query_params.get("active")
        if module:
            queryset = queryset.filter(module_code=module)
        if active in ("true", "false"):
            queryset = queryset.filter(is_active=active == "true")
        return paginate(request, queryset, PermissionSerializer)


@extend_schema(tags=["Permissions"])
class PermissionDetailView(BaseAccessView):
    serializer_class = PermissionSerializer
    def get(self, request, permission_id):
        require(request, "access.permissions.view")
        return success_response(PermissionSerializer(get_or_404(Permission, permission_id)).data, request=request)


@extend_schema(tags=["Permissions"])
class PermissionModulesView(BaseAccessView):
    serializer_class = PermissionSerializer
    def get(self, request):
        require(request, "access.permissions.list")
        modules = Permission.objects.values_list("module_code", flat=True).distinct().order_by("module_code")
        return success_response({"modules": list(modules)}, request=request)


@extend_schema(tags=["Permissions"])
class PermissionRegisterView(BaseAccessView):
    serializer_class = PermissionRegisterSerializer
    def post(self, request):
        require(request, "access.permissions.register")
        serializer = PermissionRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        permission = PermissionService().register_permission(serializer.validated_data, request.user, request)
        return success_response(PermissionSerializer(permission).data, message="Permission registered.", status_code=status.HTTP_201_CREATED, request=request)


@extend_schema(tags=["Permissions"])
class PermissionVerifyView(BaseAccessView):
    serializer_class = PermissionSerializer
    def post(self, request):
        require(request, "access.permissions.verify")
        return success_response(PermissionService().validate_permission_registry(), request=request)


@extend_schema(tags=["Roles"])
class RoleListView(BaseAccessView):
    serializer_class = RoleSerializer
    def get(self, request):
        require(request, "access.roles.list")
        queryset = Role.objects.annotate(permission_count=Count("role_permissions")).order_by("display_order", "code")
        role_type = request.query_params.get("role_type")
        active = request.query_params.get("active")
        if role_type:
            queryset = queryset.filter(role_type=role_type)
        if active in ("true", "false"):
            queryset = queryset.filter(is_active=active == "true")
        return paginate(request, queryset, RoleSerializer)

    def post(self, request):
        require(request, "access.roles.create")
        serializer = RoleWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = RoleService().create_role(serializer.validated_data, request.user, context=request)
        return success_response(RoleSerializer(role).data, message="Role created.", status_code=status.HTTP_201_CREATED, request=request)


@extend_schema(tags=["Roles"])
class RoleDetailView(BaseAccessView):
    serializer_class = RoleSerializer
    def get(self, request, role_id):
        require(request, "access.roles.view")
        role = Role.objects.annotate(permission_count=Count("role_permissions")).filter(pk=role_id).first()
        if not role:
            raise AccessControlNotFoundError("Role not found.")
        return success_response(RoleSerializer(role).data, request=request)

    def patch(self, request, role_id):
        require(request, "access.roles.update")
        role = get_or_404(Role, role_id)
        serializer = RoleUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        reason = data.pop("change_reason", "")
        role = RoleService().update_role(role, data, request.user, reason, request)
        return success_response(RoleSerializer(role).data, message="Role updated.", request=request)


@extend_schema(tags=["Roles"])
class RoleActivationView(BaseAccessView):
    serializer_class = RoleSerializer
    active = True
    permission_code = "access.roles.activate"

    def post(self, request, role_id):
        require(request, self.permission_code)
        role = RoleService().set_active(get_or_404(Role, role_id), self.active, request.user, request)
        return success_response(RoleSerializer(role).data, message="Role state updated.", request=request)


class RoleDeactivationView(RoleActivationView):
    active = False
    permission_code = "access.roles.deactivate"


@extend_schema(tags=["Roles"])
class RoleCloneView(BaseAccessView):
    serializer_class = CloneRoleSerializer
    def post(self, request, role_id):
        require(request, "access.roles.clone")
        serializer = CloneRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = RoleService().clone_role(get_or_404(Role, role_id), serializer.validated_data["code"], serializer.validated_data["name"], request.user, request)
        return success_response(RoleSerializer(role).data, message="Role cloned.", status_code=status.HTTP_201_CREATED, request=request)


@extend_schema(tags=["Roles"])
class RolePermissionsView(BaseAccessView):
    serializer_class = RolePermissionSerializer
    def get(self, request, role_id):
        require(request, "access.roles.view")
        role = get_or_404(Role, role_id)
        return success_response(RolePermissionSerializer(role.role_permissions.select_related("permission"), many=True).data, request=request)

    def post(self, request, role_id):
        require(request, "access.roles.assign")
        role = get_or_404(Role, role_id)
        serializer = RolePermissionWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = RoleService().assign_permissions(role, serializer.validated_data["permissions"], request.user, request)
        return success_response({"role": role.code, "version": role.version}, message="Role permissions assigned.", request=request)


@extend_schema(tags=["Roles"])
class RolePermissionDeleteView(BaseAccessView):
    serializer_class = RolePermissionSerializer
    def delete(self, request, role_id, permission_id):
        require(request, "access.roles.revoke")
        role = get_or_404(Role, role_id)
        permission = get_or_404(Permission, permission_id)
        RoleService().remove_permission(role, permission, request.user, request)
        return success_response({"removed": True}, message="Permission removed from role.", request=request)


@extend_schema(tags=["Roles"])
class RoleHistoryView(BaseAccessView):
    serializer_class = RoleRevisionSerializer
    def get(self, request, role_id):
        require(request, "access.roles.audit")
        role = get_or_404(Role, role_id)
        return paginate(request, role.revisions.all(), RoleRevisionSerializer)


@extend_schema(tags=["Role Assignments"])
class AssignmentListView(BaseAccessView):
    serializer_class = UserRoleAssignmentSerializer
    def get(self, request):
        require(request, "access.assignments.list")
        queryset = UserRoleAssignment.objects.select_related("user", "role", "assigned_by").all()
        status_filter = request.query_params.get("status")
        role_code = request.query_params.get("role")
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        if role_code:
            queryset = queryset.filter(role__code=role_code)
        return paginate(request, queryset, UserRoleAssignmentSerializer)

    def post(self, request):
        serializer = AssignmentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        target = User.objects.filter(pk=data["user_id"]).first()
        if target is None:
            raise AccessControlNotFoundError("Target user not found.")
        role = Role.objects.filter(code=data["role_code"]).first()
        if role is None:
            raise AccessControlNotFoundError("Target role not found.")
        assignment = RoleAssignmentService().assign_role(
            request.user, target, role, data["scope_type"], data.get("scope_id"), data.get("reason", ""), data.get("valid_until"), request
        )
        return success_response(UserRoleAssignmentSerializer(assignment).data, message="Role assignment created.", status_code=status.HTTP_201_CREATED, request=request)


@extend_schema(tags=["Role Assignments"])
class AssignmentDetailView(BaseAccessView):
    serializer_class = UserRoleAssignmentSerializer
    def get(self, request, assignment_id):
        assignment = get_or_404(UserRoleAssignment, assignment_id)
        if assignment.user_id != request.user.id:
            require(request, "access.assignments.view")
        return success_response(UserRoleAssignmentSerializer(assignment).data, request=request)


class AssignmentOperationView(BaseAccessView):
    operation = "revoke"
    serializer_class = ReasonSerializer

    def post(self, request, assignment_id):
        assignment = get_or_404(UserRoleAssignment, assignment_id)
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        service = RoleAssignmentService()
        if self.operation == "revoke":
            assignment = service.revoke_assignment(request.user, assignment, serializer.validated_data.get("reason", ""), request)
        elif self.operation == "suspend":
            assignment = service.suspend_assignment(request.user, assignment, serializer.validated_data.get("reason", ""), request)
        else:
            assignment = service.restore_assignment(request.user, assignment, request)
        return success_response(UserRoleAssignmentSerializer(assignment).data, message=f"Assignment {self.operation} completed.", request=request)


@extend_schema(tags=["Role Assignments"])
class UserRolesView(BaseAccessView):
    serializer_class = UserRoleAssignmentSerializer
    def get(self, request, user_id):
        if str(request.user.id) != str(user_id):
            require(request, "access.assignments.view")
        queryset = UserRoleAssignment.objects.filter(user_id=user_id).select_related("role")
        return paginate(request, queryset, UserRoleAssignmentSerializer)


@extend_schema(tags=["Role Assignments"])
class UserPermissionsView(BaseAccessView):
    serializer_class = UserRoleAssignmentSerializer
    def get(self, request, user_id):
        if str(request.user.id) != str(user_id):
            require(request, "access.assignments.view")
        target = get_or_404(User, user_id)
        return success_response({"permissions": AuthorizationService().get_effective_permissions(target)}, request=request)


@extend_schema(tags=["Role Approvals"])
class ApprovalListView(BaseAccessView):
    serializer_class = ApprovalSerializer
    def get(self, request):
        require(request, "access.approvals.list")
        queryset = RoleAssignmentApproval.objects.select_related("assignment", "assignment__role", "assignment__user")
        decision = request.query_params.get("decision")
        if decision:
            queryset = queryset.filter(decision=decision)
        return paginate(request, queryset, ApprovalSerializer)


@extend_schema(tags=["Role Approvals"])
class ApprovalDetailView(BaseAccessView):
    serializer_class = ApprovalSerializer
    def get(self, request, approval_id):
        require(request, "access.approvals.view")
        return success_response(ApprovalSerializer(get_or_404(RoleAssignmentApproval, approval_id)).data, request=request)


class ApprovalDecisionView(BaseAccessView):
    decision = "approve"
    serializer_class = ReasonSerializer

    def post(self, request, approval_id):
        approval = get_or_404(RoleAssignmentApproval, approval_id)
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        service = ApprovalService()
        result = service.approve(request.user, approval, serializer.validated_data.get("reason", ""), request) if self.decision == "approve" else service.reject(request.user, approval, serializer.validated_data.get("reason", ""), request)
        return success_response({"assignment_id": str(result.id), "status": result.status}, message=f"Approval {self.decision} completed.", request=request)


@extend_schema(tags=["Current User Access"])
class MyRolesView(BaseAccessView):
    serializer_class = UserRoleAssignmentSerializer
    def get(self, request):
        queryset = UserRoleAssignment.objects.filter(user=request.user).select_related("role")
        return paginate(request, queryset, UserRoleAssignmentSerializer)


@extend_schema(tags=["Current User Access"])
class MyPermissionsView(BaseAccessView):
    serializer_class = UserRoleAssignmentSerializer
    def get(self, request):
        return success_response({"permissions": AuthorizationService().get_effective_permissions(request.user)}, request=request)


@extend_schema(tags=["Current User Access"])
class MyAccessSummaryView(BaseAccessView):
    serializer_class = UserRoleAssignmentSerializer
    def get(self, request):
        service = AuthorizationService()
        return success_response({"roles": service.get_active_roles(request.user), "permissions": service.get_effective_permissions(request.user)}, request=request)


@extend_schema(tags=["Current User Access"])
class CheckPermissionView(BaseAccessView):
    serializer_class = CheckPermissionSerializer
    def post(self, request):
        serializer = CheckPermissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        service = AuthorizationService()
        if data.get("scope_type"):
            granted = service.has_scoped_permission(request.user, data["permission_code"], {"type": data["scope_type"], "id": data.get("scope_id")}, request)
        else:
            granted = service.has_permission(request.user, data["permission_code"], request)
        return success_response({"permission_code": data["permission_code"], "granted": granted}, request=request)


@extend_schema(tags=["Scope Management"])
class ScopeListView(BaseAccessView):
    serializer_class = ScopeDefinitionSerializer
    def get(self, request):
        require(request, "access.scopes.list")
        return paginate(request, ScopeDefinition.objects.all().order_by("code"), ScopeDefinitionSerializer)


@extend_schema(tags=["Scope Management"])
class ScopeRegisterView(BaseAccessView):
    serializer_class = ScopeRegisterSerializer
    def post(self, request):
        require(request, "access.scopes.register")
        serializer = ScopeRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        scope = ScopeService().register_scope_definition(serializer.validated_data, request.user)
        return success_response(ScopeDefinitionSerializer(scope).data, message="Scope registered.", status_code=status.HTTP_201_CREATED, request=request)


@extend_schema(tags=["Scope Management"])
class ScopeDetailView(BaseAccessView):
    serializer_class = ScopeDefinitionSerializer
    def get(self, request, scope_id):
        require(request, "access.scopes.view")
        return success_response(ScopeDefinitionSerializer(get_or_404(ScopeDefinition, scope_id)).data, request=request)


@extend_schema(tags=["Authorization Audit"])
class AuditListView(BaseAccessView):
    serializer_class = AuthorizationAuditSerializer
    def get(self, request):
        require(request, "access.audit.list")
        queryset = AuthorizationAuditEvent.objects.select_related("actor", "target_user", "role", "permission")
        action = request.query_params.get("action")
        if action:
            queryset = queryset.filter(action=action)
        return paginate(request, queryset, AuthorizationAuditSerializer)


@extend_schema(tags=["Authorization Audit"])
class AuditDetailView(BaseAccessView):
    serializer_class = AuthorizationAuditSerializer
    def get(self, request, audit_id):
        require(request, "access.audit.view")
        return success_response(AuthorizationAuditSerializer(get_or_404(AuthorizationAuditEvent, audit_id)).data, request=request)
