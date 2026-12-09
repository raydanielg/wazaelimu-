from rest_framework import serializers

from apps.access_control.models import (
    AuthorizationAuditEvent,
    Permission,
    Role,
    RoleAssignmentApproval,
    RolePermission,
    RoleRevision,
    ScopeDefinition,
    UserRoleAssignment,
)


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ("id", "code", "name", "description", "module_code", "resource_type", "action", "permission_category", "is_active", "is_system", "is_sensitive", "requires_mfa", "requires_recent_authentication", "created_at", "updated_at")
        read_only_fields = fields


class PermissionRegisterSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=160)
    name = serializers.CharField(max_length=160)
    description = serializers.CharField(required=False, allow_blank=True)
    module_code = serializers.CharField(max_length=80)
    resource_type = serializers.CharField(max_length=80)
    action = serializers.CharField(max_length=40)
    permission_category = serializers.CharField(required=False, default="general")
    is_sensitive = serializers.BooleanField(required=False, default=False)
    requires_mfa = serializers.BooleanField(required=False, default=False)
    requires_recent_authentication = serializers.BooleanField(required=False, default=False)


class RoleSerializer(serializers.ModelSerializer):
    permission_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Role
        fields = ("id", "code", "name", "description", "role_type", "is_system", "is_privileged", "is_assignable", "is_active", "requires_mfa", "requires_recent_authentication", "version", "display_order", "permission_count", "created_at", "updated_at")
        read_only_fields = ("id", "role_type", "is_system", "version", "created_at", "updated_at")


class RoleWriteSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=100)
    name = serializers.CharField(max_length=160)
    description = serializers.CharField(required=False, allow_blank=True)
    is_privileged = serializers.BooleanField(required=False, default=False)
    is_assignable = serializers.BooleanField(required=False, default=True)
    requires_mfa = serializers.BooleanField(required=False, default=False)
    requires_recent_authentication = serializers.BooleanField(required=False, default=False)
    display_order = serializers.IntegerField(required=False, default=100)


class RoleUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=160, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    is_assignable = serializers.BooleanField(required=False)
    requires_mfa = serializers.BooleanField(required=False)
    requires_recent_authentication = serializers.BooleanField(required=False)
    display_order = serializers.IntegerField(required=False)
    change_reason = serializers.CharField(required=False, allow_blank=True)


class RolePermissionSerializer(serializers.ModelSerializer):
    permission = PermissionSerializer(read_only=True)

    class Meta:
        model = RolePermission
        fields = ("id", "permission", "created_at")


class RolePermissionWriteSerializer(serializers.Serializer):
    permissions = serializers.ListField(child=serializers.CharField(), allow_empty=False)


class CloneRoleSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=100)
    name = serializers.CharField(max_length=160)


class UserRoleAssignmentSerializer(serializers.ModelSerializer):
    role_code = serializers.CharField(source="role.code", read_only=True)
    user_email = serializers.CharField(source="user.email", read_only=True)

    class Meta:
        model = UserRoleAssignment
        fields = ("id", "user", "user_email", "role", "role_code", "scope_type", "scope_id", "status", "assigned_by", "assignment_reason", "valid_from", "valid_until", "activated_at", "revoked_at", "revoked_by", "revocation_reason", "approval_status", "created_at", "updated_at")
        read_only_fields = fields


class AssignmentCreateSerializer(serializers.Serializer):
    user_id = serializers.UUIDField()
    role_code = serializers.CharField()
    scope_type = serializers.ChoiceField(choices=("global", "self", "organization", "institution", "department", "resource", "assigned_queue"), default="global")
    scope_id = serializers.UUIDField(required=False, allow_null=True)
    reason = serializers.CharField(required=False, allow_blank=True)
    valid_until = serializers.DateTimeField(required=False, allow_null=True)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True)


class ApprovalSerializer(serializers.ModelSerializer):
    assignment = UserRoleAssignmentSerializer(read_only=True)

    class Meta:
        model = RoleAssignmentApproval
        fields = ("id", "assignment", "requested_by", "reviewed_by", "decision", "decision_reason", "requested_at", "reviewed_at", "expires_at", "created_at")
        read_only_fields = fields


class ScopeDefinitionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ScopeDefinition
        fields = ("id", "code", "name", "description", "scope_type", "supported_module", "is_active", "created_at", "updated_at")
        read_only_fields = fields


class ScopeRegisterSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=120)
    name = serializers.CharField(max_length=160)
    description = serializers.CharField(required=False, allow_blank=True)
    scope_type = serializers.ChoiceField(choices=AssignmentCreateSerializer().fields["scope_type"].choices)
    supported_module = serializers.CharField(required=False, allow_blank=True)


class RoleRevisionSerializer(serializers.ModelSerializer):
    class Meta:
        model = RoleRevision
        fields = ("id", "role", "version", "previous_configuration", "new_configuration", "change_reason", "actor", "created_at")
        read_only_fields = fields


class AuthorizationAuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuthorizationAuditEvent
        fields = ("id", "actor", "target_user", "action", "role", "permission", "scope_type", "scope_id", "result", "reason", "correlation_id", "safe_metadata", "created_at")
        read_only_fields = fields


class CheckPermissionSerializer(serializers.Serializer):
    permission_code = serializers.CharField()
    scope_type = serializers.ChoiceField(choices=AssignmentCreateSerializer().fields["scope_type"].choices, required=False)
    scope_id = serializers.UUIDField(required=False)
