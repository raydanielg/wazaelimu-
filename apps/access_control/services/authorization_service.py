import logging
from datetime import timedelta

from django.utils import timezone

from apps.access_control.models import Permission, UserRoleAssignment
from apps.access_control.services.ownership_service import OwnershipService
from apps.access_control.services.permission_cache_service import PermissionCacheService
from apps.access_control.services.scope_service import ScopeService

logger = logging.getLogger(__name__)

SEPARATION_CONFLICTS = {
    "content.resources.approve": {"finance_officer"},
    "content.resources.reject": {"finance_officer"},
    "content.resources.publish": {"finance_officer"},
    "finance.ledger.reconcile": {"reviewer_moderator"},
    "finance.refunds.approve": {"reviewer_moderator"},
    "finance.payouts.approve": {"reviewer_moderator"},
}


class AuthorizationService:
    def __init__(self):
        self.cache = PermissionCacheService()
        self.scopes = ScopeService()

    def account_allowed(self, user):
        return bool(user and user.is_authenticated and user.is_active and getattr(user, "account_status", "active") == "active")

    def active_assignment_queryset(self, user):
        now = timezone.now()
        return UserRoleAssignment.objects.filter(
            user=user,
            status="active",
            valid_from__lte=now,
            role__is_active=True,
            approval_status="approved",
        ).filter(models_q_valid_until(now)).select_related("role").prefetch_related("role__role_permissions__permission")

    def _load_effective(self, user):
        assignments = []
        for assignment in self.active_assignment_queryset(user):
            codes = [rp.permission.code for rp in assignment.role.role_permissions.all() if rp.permission.is_active]
            assignments.append({
                "assignment_id": str(assignment.id), "role": assignment.role.code, "scope_type": assignment.scope_type,
                "scope_id": str(assignment.scope_id), "permissions": codes,
                "role_requires_mfa": assignment.role.requires_mfa,
                "role_requires_recent_authentication": assignment.role.requires_recent_authentication,
            })
        return {"generated_at": timezone.now().isoformat(), "assignments": assignments}

    def get_effective_permission_map(self, user):
        if not self.account_allowed(user):
            return {"assignments": []}
        cached = self.cache.get_effective(user.id)
        if cached is not None:
            return cached
        payload = self._load_effective(user)
        self.cache.set_effective(user.id, payload)
        return payload

    def _scope_matches(self, assignment, scope=None):
        if scope is None:
            return assignment["scope_type"] == "global"
        scope_type = scope.get("type") if isinstance(scope, dict) else getattr(scope, "type", None)
        scope_id = scope.get("id") if isinstance(scope, dict) else getattr(scope, "id", None)
        if assignment["scope_type"] == "global":
            return True
        if assignment["scope_type"] == "self" and scope_type == "self":
            return True
        return bool(scope_type and assignment["scope_type"] == scope_type and str(assignment["scope_id"]) == str(scope_id))

    def _security_context_allowed(self, user, permission, context=None, assignment=None):
        requires_mfa = permission.requires_mfa or bool(assignment and assignment.get("role_requires_mfa"))
        requires_recent = permission.requires_recent_authentication or bool(assignment and assignment.get("role_requires_recent_authentication"))
        if not requires_mfa and not requires_recent:
            return True
        request = context.get("request") if isinstance(context, dict) else context
        session = getattr(request, "auth_session", None)
        if session is None:
            return False
        if requires_mfa and not session.mfa_verified_at:
            return False
        return not (requires_recent and session.created_at < timezone.now() - timedelta(minutes=30))

    def _matching_assignment_grants(self, effective, permission, permission_code, scope, context):
        return any(
            permission_code in assignment["permissions"]
            and self._scope_matches(assignment, scope)
            and self._security_context_allowed(None, permission, context, assignment)
            for assignment in effective["assignments"]
        )

    def _conflict_denied(self, user, permission_code, effective):
        conflicting_roles = SEPARATION_CONFLICTS.get(permission_code, set())
        active_roles = {assignment["role"] for assignment in effective["assignments"]}
        return bool(conflicting_roles & active_roles)

    def _record_sensitive_denial(self, user, permission, reason):
        if not permission.is_sensitive:
            return
        try:
            from apps.access_control.services.authorization_audit_service import (
                AuthorizationAuditService,
            )

            AuthorizationAuditService().record(
                "authorization.denied_sensitive",
                user,
                permission=permission,
                result="denied",
                reason=reason,
            )
        except Exception:
            logger.warning("Failed to record sensitive authorization denial", exc_info=True)

    def has_permission(self, user, permission_code, context=None):
        try:
            permission = Permission.objects.filter(code=permission_code, is_active=True).first()
            if not permission or not self.account_allowed(user):
                return False
            effective = self.get_effective_permission_map(user)
            if self._conflict_denied(user, permission_code, effective):
                self._record_sensitive_denial(user, permission, "separation_of_duties_conflict")
                return False
            granted = self._matching_assignment_grants(effective, permission, permission_code, None, context)
            if not granted:
                self._record_sensitive_denial(user, permission, "no_active_matching_assignment_or_security_context")
            return granted
        except Exception:
            logger.warning("RBAC permission evaluation failed closed", exc_info=True)
            return False

    def has_any_permission(self, user, permission_codes, context=None):
        return any(self.has_permission(user, code, context) for code in permission_codes)

    def has_all_permissions(self, user, permission_codes, context=None):
        return all(self.has_permission(user, code, context) for code in permission_codes)

    def has_scoped_permission(self, user, permission_code, scope, context=None):
        try:
            permission = Permission.objects.filter(code=permission_code, is_active=True).first()
            if not permission or not self.account_allowed(user):
                return False
            effective = self.get_effective_permission_map(user)
            if self._conflict_denied(user, permission_code, effective):
                self._record_sensitive_denial(user, permission, "separation_of_duties_conflict")
                return False
            granted = self._matching_assignment_grants(effective, permission, permission_code, scope, context)
            if not granted:
                self._record_sensitive_denial(user, permission, "no_active_matching_assignment_or_security_context")
            return granted
        except Exception:
            logger.warning("RBAC scoped permission evaluation failed closed", exc_info=True)
            return False

    def can_access_object(self, user, permission_code, obj, context=None):
        if obj is None:
            return False
        owner_id = self.scopes.object_owner_id(obj)
        is_owner = bool(owner_id and str(owner_id) == str(getattr(user, "id", "")))
        if permission_code in {"content.resources.approve", "content.resources.reject", "content.resources.publish"} and is_owner:
            return False
        permission = Permission.objects.filter(code=permission_code, is_active=True).first()
        if permission and (permission.resource_type == "own" or permission.resource_type.startswith("own_")) and not is_owner:
            return False
        scope_type, scope_id = self.scopes.object_scope(obj)
        if is_owner and self.has_scoped_permission(user, permission_code, {"type": "self", "id": str(user.id)}, context):
            return True
        return self.has_scoped_permission(user, permission_code, {"type": scope_type, "id": scope_id}, context)

    def is_object_owner(self, user, obj):
        return OwnershipService().is_object_owner(user, obj)

    def get_effective_permissions(self, user, scope=None):
        effective = self.get_effective_permission_map(user)
        codes = set()
        for assignment in effective["assignments"]:
            if self._scope_matches(assignment, scope):
                codes.update(assignment["permissions"])
        return sorted(codes)

    def get_active_roles(self, user, scope=None):
        effective = self.get_effective_permission_map(user)
        return sorted({assignment["role"] for assignment in effective["assignments"] if self._scope_matches(assignment, scope)})

    def explain_authorization_decision(self, user, permission_code, context=None):
        permission = Permission.objects.filter(code=permission_code).first()
        effective = self.get_effective_permission_map(user)
        matching = []
        for assignment in effective["assignments"]:
            if permission_code in assignment["permissions"]:
                matching.append({key: assignment[key] for key in ("assignment_id", "role", "scope_type", "scope_id")})
        return {
            "permission_exists": bool(permission),
            "permission_active": bool(permission and permission.is_active),
            "account_allowed": self.account_allowed(user),
            "granted": self.has_permission(user, permission_code, context),
            "matching_assignments": matching,
            "active_roles": sorted({item["role"] for item in effective["assignments"]}),
        }

    def can_manage_user_role(self, actor, target_role, scope=None, context=None):
        if target_role.is_privileged or target_role.code == "super_administrator":
            return self.has_permission(actor, "access.privileged_roles.assign", context)
        return self.has_permission(actor, "access.assignments.assign", context)


def models_q_valid_until(now):
    from django.db import models

    return models.Q(valid_until__isnull=True) | models.Q(valid_until__gt=now)
