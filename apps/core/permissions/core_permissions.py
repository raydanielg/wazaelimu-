from rest_framework.permissions import BasePermission


class CorePermission(BasePermission):
    """Module 01 permission boundary; Module 03 will provide the complete RBAC provider."""

    def has_permission(self, request, view):
        required = getattr(view, "required_permission", None)
        if required is None:
            required = getattr(view, "required_permissions", {}).get(getattr(view, "action", ""))
        if not required:
            return False
        user = request.user
        if not user or not user.is_authenticated:
            return False
        return bool(user.is_superuser or user.has_perm(f"core.{required}"))
