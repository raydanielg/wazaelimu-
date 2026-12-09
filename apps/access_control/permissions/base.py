from datetime import timedelta

from django.utils import timezone
from rest_framework.permissions import BasePermission

from apps.access_control.services.authorization_service import AuthorizationService


class IsAuthenticatedAndActive(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and getattr(user, "account_status", "active") == "active")


class HasRBACPermission(BasePermission):
    required_permission = None

    def has_permission(self, request, view):
        code = getattr(view, "required_permission", None) or self.required_permission
        if not code:
            return False
        return AuthorizationService().has_permission(request.user, code, request)

    def has_object_permission(self, request, view, obj):
        code = getattr(view, "required_permission", None) or self.required_permission
        return AuthorizationService().can_access_object(request.user, code, obj, request)


class HasAnyRBACPermission(BasePermission):
    def has_permission(self, request, view):
        codes = getattr(view, "required_any_permissions", [])
        return AuthorizationService().has_any_permission(request.user, codes, request)


class HasAllRBACPermissions(BasePermission):
    def has_permission(self, request, view):
        codes = getattr(view, "required_all_permissions", [])
        return AuthorizationService().has_all_permissions(request.user, codes, request)


class HasScopedPermission(HasRBACPermission):
    scope = None

    def has_permission(self, request, view):
        code = getattr(view, "required_permission", None) or self.required_permission
        scope = getattr(view, "authorization_scope", None) or self.scope
        return bool(code and scope and AuthorizationService().has_scoped_permission(request.user, code, scope, request))


class HasObjectOwnership(BasePermission):
    def has_object_permission(self, request, view, obj):
        return AuthorizationService().is_object_owner(request.user, obj)


class RequiresMFA(BasePermission):
    def has_permission(self, request, view):
        session = getattr(request, "auth_session", None)
        return bool(session and session.mfa_verified_at)


class RequiresRecentAuthentication(BasePermission):
    minutes = 30

    def has_permission(self, request, view):
        session = getattr(request, "auth_session", None)
        return bool(session and session.created_at >= timezone.now() - timedelta(minutes=self.minutes))


class IsSuperAdministrator(BasePermission):
    def has_permission(self, request, view):
        return AuthorizationService().has_permission(request.user, "access.privileged_roles.assign", request)
