import re

from django.db import transaction

from apps.access_control.exceptions import (
    AccessControlConflictError,
    AccessControlValidationError,
    PermissionDeniedError,
)
from apps.access_control.models import Permission
from apps.access_control.services.authorization_audit_service import AuthorizationAuditService
from apps.access_control.services.permission_cache_service import PermissionCacheService

CODE_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+){1,}$")


class PermissionService:
    def assert_actor_permission(self, actor, permission_code, context=None):
        if actor is None:
            return
        from apps.access_control.services.authorization_service import AuthorizationService

        if not AuthorizationService().has_permission(actor, permission_code, context):
            raise PermissionDeniedError("You do not have permission to administer the permission registry.")

    def validate_code(self, code):
        if not CODE_RE.fullmatch(code or ""):
            raise AccessControlValidationError("Permission code must be a lowercase dotted module resource action code.")
        return code

    def register_permission(self, data, actor=None, context=None):
        self.assert_actor_permission(actor, "access.permissions.register", context)
        code = self.validate_code(data["code"])
        from apps.access_control.constants import ACTIONS

        if data["action"] not in ACTIONS:
            raise AccessControlValidationError("Unsupported permission action.")
        with transaction.atomic():
            existing = Permission.objects.select_for_update().filter(code=code).first()
            if existing:
                if not data.get("merge_existing", False):
                    return existing
                changed = False
                for field in ("description", "permission_category", "is_sensitive", "requires_mfa", "requires_recent_authentication"):
                    value = data.get(field, getattr(existing, field))
                    if getattr(existing, field) != value:
                        setattr(existing, field, value)
                        changed = True
                if existing.is_active != data.get("is_active", True):
                    existing.is_active = data.get("is_active", True)
                    changed = True
                if changed:
                    existing.save()
                    self._invalidate_role_users(existing)
                return existing
            permission = Permission.objects.create(
                code=code,
                name=data.get("name") or code,
                description=data.get("description", ""),
                module_code=data["module_code"],
                resource_type=data["resource_type"],
                action=data["action"],
                permission_category=data.get("permission_category", "general"),
                is_active=data.get("is_active", True),
                is_system=data.get("is_system", False),
                is_sensitive=data.get("is_sensitive", False),
                requires_mfa=data.get("requires_mfa", False),
                requires_recent_authentication=data.get("requires_recent_authentication", False),
            )
            AuthorizationAuditService().record("permission.registered", actor, permission=permission, metadata={"code": permission.code})
            return permission

    def register_permission_batch(self, items, actor=None, context=None):
        return [self.register_permission(item, actor, context) for item in items]

    def validate_permission_registry(self):
        inactive_system = Permission.objects.filter(is_system=True, is_active=False).count()
        missing_actions = Permission.objects.exclude(action__in=__import__("apps.access_control.constants", fromlist=["ACTIONS"]).ACTIONS).count()
        return {"valid": missing_actions == 0, "permission_count": Permission.objects.count(), "inactive_system_permissions": inactive_system, "invalid_actions": missing_actions}

    def deactivate_permission(self, permission, actor=None):
        return self.set_active(permission, False, actor)

    def activate_permission(self, permission, actor=None):
        return self.set_active(permission, True, actor)

    def set_active(self, permission, active, actor=None, context=None):
        self.assert_actor_permission(actor, "access.permissions.manage", context)
        if permission.is_system and not active and permission.code.startswith("access."):
            raise AccessControlConflictError("Critical access-control permissions cannot be deactivated.")
        permission.is_active = active
        permission.save(update_fields=("is_active", "updated_at"))
        self._invalidate_role_users(permission)
        AuthorizationAuditService().record("permission.activated" if active else "permission.deactivated", actor, permission=permission)
        return permission

    def _invalidate_role_users(self, permission):
        from apps.access_control.models import UserRoleAssignment

        user_ids = UserRoleAssignment.objects.filter(role__role_permissions__permission=permission, status="active").values_list("user_id", flat=True)
        PermissionCacheService().invalidate_users(user_ids)
