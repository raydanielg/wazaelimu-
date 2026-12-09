from django.contrib import admin

from apps.access_control.models import (
    AuthorizationAuditEvent,
    AuthorizationPolicy,
    Permission,
    Role,
    RoleAssignmentApproval,
    RolePermission,
    RoleRevision,
    ScopeDefinition,
    UserRoleAssignment,
)
from apps.access_control.services.permission_service import PermissionService
from apps.access_control.services.role_service import RoleService
from apps.access_control.services.scope_service import ScopeService


class NoBulkDeleteMixin:
    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


class ReadOnlyAccessControlAdmin(NoBulkDeleteMixin, admin.ModelAdmin):
    actions = ()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Permission)
class PermissionAdmin(NoBulkDeleteMixin, admin.ModelAdmin):
    list_display = ("code", "module_code", "resource_type", "action", "permission_category", "is_sensitive", "is_system", "is_active")
    list_filter = ("module_code", "action", "permission_category", "is_sensitive", "is_system", "is_active")
    search_fields = ("code", "name", "description")
    readonly_fields = ("is_system", "created_at", "updated_at")
    ordering = ("code",)

    def save_model(self, request, obj, form, change):
        data = {field: getattr(obj, field) for field in ("code", "name", "description", "module_code", "resource_type", "action", "permission_category", "is_sensitive", "requires_mfa", "requires_recent_authentication")}
        saved = PermissionService().register_permission(data, request.user)
        obj.pk = saved.pk

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Role)
class RoleAdmin(NoBulkDeleteMixin, admin.ModelAdmin):
    list_display = ("code", "name", "role_type", "is_privileged", "is_assignable", "is_active", "version", "display_order")
    list_filter = ("role_type", "is_privileged", "is_assignable", "is_active", "requires_mfa")
    search_fields = ("code", "name", "description")
    readonly_fields = ("role_type", "is_system", "version", "created_by", "updated_by", "created_at", "updated_at")
    ordering = ("display_order", "code")

    def save_model(self, request, obj, form, change):
        if change:
            data = {field: getattr(obj, field) for field in ("name", "description", "is_assignable", "requires_mfa", "requires_recent_authentication", "display_order")}
            original = Role.objects.get(pk=obj.pk)
            RoleService().update_role(original, data, request.user, "Django admin role update")
        else:
            data = {field: getattr(obj, field) for field in ("code", "name", "description", "is_privileged", "is_assignable", "requires_mfa", "requires_recent_authentication", "display_order")}
            saved = RoleService().create_role(data, request.user)
            obj.pk = saved.pk

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RolePermission)
class RolePermissionAdmin(ReadOnlyAccessControlAdmin):
    list_display = ("role", "permission", "granted_by", "created_at")
    list_filter = ("role__role_type", "permission__module_code")
    search_fields = ("role__code", "permission__code")
    list_select_related = ("role", "permission", "granted_by")


@admin.register(UserRoleAssignment)
class UserRoleAssignmentAdmin(ReadOnlyAccessControlAdmin):
    list_display = ("user", "role", "scope_type", "scope_id", "status", "approval_status", "valid_from", "valid_until", "revoked_at")
    list_filter = ("status", "approval_status", "scope_type", "role")
    search_fields = ("user__email", "user__phone_number", "role__code", "assignment_reason")
    readonly_fields = [field.name for field in UserRoleAssignment._meta.fields]
    list_select_related = ("user", "role", "assigned_by", "revoked_by")


@admin.register(RoleAssignmentApproval)
class RoleAssignmentApprovalAdmin(ReadOnlyAccessControlAdmin):
    list_display = ("assignment", "requested_by", "reviewed_by", "decision", "requested_at", "reviewed_at", "expires_at")
    list_filter = ("decision", "requested_at")
    search_fields = ("assignment__user__email", "assignment__role__code", "requested_by__email")


@admin.register(ScopeDefinition)
class ScopeDefinitionAdmin(NoBulkDeleteMixin, admin.ModelAdmin):
    list_display = ("code", "scope_type", "supported_module", "is_active", "updated_at")
    list_filter = ("scope_type", "is_active", "supported_module")
    search_fields = ("code", "name", "description")
    readonly_fields = ("created_at", "updated_at")

    def save_model(self, request, obj, form, change):
        data = {field: getattr(obj, field) for field in ("code", "name", "description", "scope_type", "supported_module")}
        saved = ScopeService().register_scope_definition(data, request.user)
        obj.pk = saved.pk


@admin.register(RoleRevision)
class RoleRevisionAdmin(ReadOnlyAccessControlAdmin):
    list_display = ("role", "version", "actor", "change_reason", "created_at")
    list_filter = ("role", "created_at")
    search_fields = ("role__code", "actor__email", "change_reason")


@admin.register(AuthorizationPolicy)
class AuthorizationPolicyAdmin(NoBulkDeleteMixin, admin.ModelAdmin):
    list_display = ("key", "name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("key", "name", "description")
    readonly_fields = ("created_at", "updated_at")


@admin.register(AuthorizationAuditEvent)
class AuthorizationAuditEventAdmin(ReadOnlyAccessControlAdmin):
    list_display = ("action", "actor", "target_user", "role", "permission", "result", "created_at")
    list_filter = ("action", "result", "scope_type", "created_at")
    search_fields = ("actor__email", "target_user__email", "role__code", "permission__code", "correlation_id")
