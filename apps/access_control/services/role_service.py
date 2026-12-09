from django.db import transaction

from apps.access_control.exceptions import (
    AccessControlConflictError,
    AccessControlValidationError,
    PermissionDeniedError,
)
from apps.access_control.models import (
    Permission,
    Role,
    RolePermission,
    RoleRevision,
    UserRoleAssignment,
)
from apps.access_control.services.authorization_audit_service import AuthorizationAuditService
from apps.access_control.services.permission_cache_service import PermissionCacheService


class RoleService:
    def snapshot(self, role):
        return {
            "code": role.code, "name": role.name, "description": role.description, "role_type": role.role_type,
            "is_system": role.is_system, "is_privileged": role.is_privileged, "is_assignable": role.is_assignable,
            "is_active": role.is_active, "requires_mfa": role.requires_mfa,
            "requires_recent_authentication": role.requires_recent_authentication, "display_order": role.display_order,
        }

    def revision(self, role, previous, actor=None, reason=""):
        RoleRevision.objects.create(role=role, version=role.version, previous_configuration=previous, new_configuration=self.snapshot(role), actor=actor, change_reason=reason)

    def assert_actor_permission(self, actor, permission_code, context=None):
        if actor is None:
            return
        from apps.access_control.services.authorization_service import AuthorizationService

        if not AuthorizationService().has_permission(actor, permission_code, context):
            raise PermissionDeniedError("You do not have permission to manage roles.")

    def assert_can_manage_system_role(self, actor, role, context=None):
        if role.is_system and actor is not None:
            from apps.access_control.services.authorization_service import AuthorizationService

            if not AuthorizationService().has_permission(actor, "access.privileged_roles.assign", context):
                raise PermissionDeniedError("System role changes require privileged authorization.")

    def create_role(self, data, actor=None, system=False, context=None):
        if data.get("is_system") and actor is not None:
            raise PermissionDeniedError("Custom administration cannot create protected system roles.")
        self.assert_actor_permission(actor, "access.roles.create", context)
        with transaction.atomic():
            role = Role.objects.create(
                code=data["code"], name=data["name"], description=data.get("description", ""),
                role_type="system" if system else "custom", is_system=bool(system),
                is_privileged=data.get("is_privileged", False), is_assignable=data.get("is_assignable", True),
                is_active=data.get("is_active", True), requires_mfa=data.get("requires_mfa", False),
                requires_recent_authentication=data.get("requires_recent_authentication", False),
                display_order=data.get("display_order", 100), created_by=actor, updated_by=actor,
            )
            self.revision(role, {}, actor, "role created")
            AuthorizationAuditService().record("role.created", actor, role=role)
            return role

    def update_role(self, role, data, actor=None, reason="", context=None):
        self.assert_can_manage_system_role(actor, role, context)
        self.assert_actor_permission(actor, "access.roles.update", context)
        previous = self.snapshot(role)
        if role.is_system:
            forbidden = {"code", "role_type", "is_system"} & set(data)
            if forbidden:
                raise AccessControlValidationError("Protected system role identity cannot be modified.")
        with transaction.atomic():
            for field in ("name", "description", "is_assignable", "requires_mfa", "requires_recent_authentication", "display_order"):
                if field in data:
                    setattr(role, field, data[field])
            if "is_privileged" in data and not role.is_system:
                role.is_privileged = bool(data["is_privileged"])
            role.version += 1
            role.updated_by = actor
            role.save()
            self.revision(role, previous, actor, reason or "role updated")
            self.invalidate_role_users(role)
            AuthorizationAuditService().record("role.modified", actor, role=role)
            return role

    def set_active(self, role, active, actor=None, context=None):
        self.assert_can_manage_system_role(actor, role, context)
        self.assert_actor_permission(actor, "access.roles.activate" if active else "access.roles.deactivate", context)
        if role.code == "super_administrator" and not active:
            raise AccessControlConflictError("The emergency super-administrator role cannot be deactivated.")
        previous = self.snapshot(role)
        role.is_active = active
        role.version += 1
        role.updated_by = actor
        role.save(update_fields=("is_active", "version", "updated_by", "updated_at"))
        self.revision(role, previous, actor, "role activated" if active else "role deactivated")
        self.invalidate_role_users(role)
        AuthorizationAuditService().record("role.activated" if active else "role.deactivated", actor, role=role)
        return role

    def clone_role(self, role, new_code, new_name, actor=None, context=None):
        if role.is_system:
            raise PermissionDeniedError("System roles cannot be cloned into privilege-equivalent custom roles.")
        self.assert_actor_permission(actor, "access.roles.clone", context)
        with transaction.atomic():
            clone = self.create_role({
                "code": new_code, "name": new_name, "description": f"Cloned from {role.code}",
                "is_privileged": False, "display_order": role.display_order,
            }, actor, context=context)
            permissions = list(role.role_permissions.values_list("permission", flat=True))
            self.assign_permissions(clone, permissions, actor, context)
            return clone

    def validate_permission_grant(self, role, permission):
        if not role.is_active or not permission.is_active:
            raise AccessControlValidationError("Inactive roles or permissions cannot be mapped.")
        if not role.is_system and permission.code == "access.privileged_roles.assign":
            raise PermissionDeniedError("Custom roles cannot receive the protected privileged-role grant permission.")

    def assign_permissions(self, role, permission_ids_or_codes, actor=None, context=None):
        self.assert_can_manage_system_role(actor, role, context)
        self.assert_actor_permission(actor, "access.roles.assign", context)
        values = list(permission_ids_or_codes)
        if values and all(isinstance(value, type(role.id)) for value in values):
            queryset = Permission.objects.select_for_update().filter(id__in=values)
        else:
            queryset = Permission.objects.select_for_update().filter(code__in=values)
        permissions = list(queryset)
        if len(permissions) != len(set(values)):
            raise AccessControlValidationError("One or more permissions were not found.")
        with transaction.atomic():
            for permission in permissions:
                self.validate_permission_grant(role, permission)
                RolePermission.objects.get_or_create(role=role, permission=permission, defaults={"granted_by": actor})
                AuthorizationAuditService().record("permission.assigned", actor, role=role, permission=permission)
            role.version += 1
            role.save(update_fields=("version", "updated_at"))
            self.invalidate_role_users(role)
        return role

    def remove_permission(self, role, permission, actor=None, context=None):
        self.assert_can_manage_system_role(actor, role, context)
        self.assert_actor_permission(actor, "access.roles.revoke", context)
        with transaction.atomic():
            deleted, _ = RolePermission.objects.filter(role=role, permission=permission).delete()
            if not deleted:
                raise AccessControlValidationError("Permission is not assigned to this role.")
            role.version += 1
            role.save(update_fields=("version", "updated_at"))
            self.invalidate_role_users(role)
            AuthorizationAuditService().record("permission.removed", actor, role=role, permission=permission)
        return role

    def invalidate_role_users(self, role):
        user_ids = UserRoleAssignment.objects.filter(role=role, status="active").values_list("user_id", flat=True)
        PermissionCacheService().invalidate_users(user_ids)

    def detect_dangerous_combinations(self, role):
        codes = set(role.role_permissions.values_list("permission__code", flat=True))
        findings = []
        if "content.resources.approve" in codes and "content.own_resources.create" in codes:
            findings.append("creator_self_approval_risk")
        if "finance.ledger.reconcile" in codes and "content.resources.approve" in codes:
            findings.append("finance_moderation_conflict")
        if "access.privileged_roles.assign" in codes and not role.is_system:
            findings.append("custom_privileged_role_grant")
        return findings
