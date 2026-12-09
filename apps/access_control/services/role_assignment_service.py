from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.access_control.constants import PRIVILEGED_ROLE_CODES
from apps.access_control.exceptions import (
    AccessControlConflictError,
    AccessControlValidationError,
    PermissionDeniedError,
    PrivilegedRoleError,
)
from apps.access_control.models import RoleAssignmentApproval, UserRoleAssignment
from apps.access_control.services.authorization_audit_service import AuthorizationAuditService
from apps.access_control.services.authorization_service import AuthorizationService
from apps.access_control.services.permission_cache_service import PermissionCacheService
from apps.access_control.services.scope_service import ScopeService


class RoleAssignmentService:
    def approval_required(self, role):
        from apps.access_control.models import AuthorizationPolicy

        policy = AuthorizationPolicy.objects.filter(key="rbac.assignment_approval", is_active=True).first()
        if policy:
            configuration = policy.configuration or {}
            role_codes = set(configuration.get("role_codes", []))
            if role.code in role_codes:
                return True
            if "all_privileged" in configuration:
                return bool(configuration["all_privileged"] and (role.is_privileged or role.code in PRIVILEGED_ROLE_CODES))
        return bool(role.is_privileged or role.code in PRIVILEGED_ROLE_CODES)

    def validate_target(self, user):
        if not user or not user.is_active or getattr(user, "account_status", "active") != "active":
            raise AccessControlValidationError("Roles cannot be assigned to inactive or non-active accounts.")

    def validate_actor(self, actor, role, target_user, context=None):
        if actor is None:
            raise PermissionDeniedError("An authenticated actor is required.")
        auth = AuthorizationService()
        if role.is_privileged or role.code in PRIVILEGED_ROLE_CODES:
            if not auth.has_permission(actor, "access.privileged_roles.assign", context):
                raise PrivilegedRoleError("Only an authorized Super Administrator can assign privileged roles.")
            if actor.id == target_user.id:
                raise PrivilegedRoleError("Privileged self-assignment is prohibited.")
        elif not auth.has_permission(actor, "access.assignments.assign", context):
            raise PermissionDeniedError("You do not have permission to assign roles.")

    def assign_role(self, actor, target_user, role, scope_type="global", scope_id=None, reason="", valid_until=None, context=None):
        self.validate_target(target_user)
        if not role.is_active or not role.is_assignable:
            raise AccessControlValidationError("The selected role is not assignable.")
        scope_type, scope_id = ScopeService().validate_scope(scope_type, scope_id)
        self.validate_actor(actor, role, target_user, context)
        now = timezone.now()
        privileged = self.approval_required(role)
        try:
            with transaction.atomic():
                duplicate = UserRoleAssignment.objects.select_for_update().filter(
                    user=target_user, role=role, scope_type=scope_type, scope_id=scope_id, status__in=("pending", "active", "suspended")
                ).first()
                if duplicate:
                    raise AccessControlConflictError("A matching active or pending assignment already exists.")
                assignment = UserRoleAssignment.objects.create(
                    user=target_user, role=role, scope_type=scope_type, scope_id=scope_id,
                    status="pending" if privileged else "active", assigned_by=actor, assignment_reason=reason,
                    valid_from=now, valid_until=valid_until, activated_at=None if privileged else now,
                    approval_status="pending" if privileged else "approved",
                )
                if privileged:
                    RoleAssignmentApproval.objects.create(
                        assignment=assignment, requested_by=actor, expires_at=now + timedelta(hours=48)
                    )
                PermissionCacheService().invalidate_user(target_user.id)
                AuthorizationAuditService().record(
                    "user_role.assigned_pending" if privileged else "user_role.assigned", actor, target_user, role,
                    scope_type=scope_type, scope_id=scope_id, metadata={"privileged": privileged}
                )
                return assignment
        except IntegrityError as exc:
            raise AccessControlConflictError("A matching active assignment already exists.") from exc

    def _validate_operation_actor(self, actor, assignment, permission, context=None):
        auth = AuthorizationService()
        if assignment.role.is_privileged or assignment.role.code in PRIVILEGED_ROLE_CODES:
            if not auth.has_permission(actor, "access.privileged_roles.assign", context):
                raise PrivilegedRoleError("Privileged assignment operation is not allowed.")
        elif not auth.has_permission(actor, permission, context):
            raise PermissionDeniedError("You do not have permission to manage this assignment.")


    def assign_role_as_system(self, target_user, role, scope_type="global", scope_id=None, reason="", valid_until=None, system_source="system"):
        """Controlled internal integration path for approved domain workflows.

        This method must only be called by trusted server-side services after their own
        authorization and business checks have completed. It never bypasses target,
        role or scope validation and never marks privileged roles active without approval.
        """
        self.validate_target(target_user)
        if not role.is_active or not role.is_assignable:
            raise AccessControlValidationError("The selected role is not assignable.")
        scope_type, scope_id = ScopeService().validate_scope(scope_type, scope_id)
        now = timezone.now()
        privileged = self.approval_required(role)
        try:
            with transaction.atomic():
                existing = UserRoleAssignment.objects.select_for_update().filter(
                    user=target_user, role=role, scope_type=scope_type, scope_id=scope_id,
                    status__in=("pending", "active", "suspended"),
                ).first()
                if existing and existing.status == "active":
                    return existing
                if existing:
                    raise AccessControlConflictError("A pending or suspended matching assignment already exists.")
                assignment = UserRoleAssignment.objects.create(
                    user=target_user, role=role, scope_type=scope_type, scope_id=scope_id,
                    status="pending" if privileged else "active", assigned_by=None,
                    assignment_reason=f"{system_source}: {reason}", valid_from=now, valid_until=valid_until,
                    activated_at=None if privileged else now,
                    approval_status="pending" if privileged else "approved",
                )
                if privileged:
                    RoleAssignmentApproval.objects.create(assignment=assignment, requested_by=None, expires_at=now + timedelta(hours=48))
                PermissionCacheService().invalidate_user(target_user.id)
                AuthorizationAuditService().record(
                    "user_role.system_assigned_pending" if privileged else "user_role.system_assigned", None, target_user, role,
                    scope_type=scope_type, scope_id=scope_id, metadata={"system_source": system_source, "privileged": privileged},
                )
                return assignment
        except IntegrityError as exc:
            existing = UserRoleAssignment.objects.filter(
                user=target_user, role=role, scope_type=scope_type, scope_id=scope_id, status="active"
            ).first()
            if existing:
                return existing
            raise AccessControlConflictError("A matching active assignment already exists.") from exc

    def revoke_assignment_as_system(self, assignment, reason="", system_source="system"):
        with transaction.atomic():
            assignment = UserRoleAssignment.objects.select_for_update().get(pk=assignment.pk)
            if assignment.status in ("revoked", "expired", "rejected"):
                return assignment
            assignment.status = "revoked"
            assignment.revoked_at = timezone.now()
            assignment.revoked_by = None
            assignment.revocation_reason = f"{system_source}: {reason}"
            assignment.save(update_fields=("status", "revoked_at", "revoked_by", "revocation_reason", "updated_at"))
            PermissionCacheService().invalidate_user(assignment.user_id)
            AuthorizationAuditService().record(
                "user_role.system_revoked", None, assignment.user, assignment.role,
                scope_type=assignment.scope_type, scope_id=assignment.scope_id,
                metadata={"system_source": system_source, "reason": reason},
            )
            return assignment

    def revoke_assignment(self, actor, assignment, reason="", context=None):
        self._validate_operation_actor(actor, assignment, "access.assignments.revoke", context)
        with transaction.atomic():
            assignment = UserRoleAssignment.objects.select_for_update().get(pk=assignment.pk)
            if assignment.status in ("revoked", "expired", "rejected"):
                return assignment
            assignment.status = "revoked"
            assignment.revoked_at = timezone.now()
            assignment.revoked_by = actor
            assignment.revocation_reason = reason
            assignment.save(update_fields=("status", "revoked_at", "revoked_by", "revocation_reason", "updated_at"))
            PermissionCacheService().invalidate_user(assignment.user_id)
            AuthorizationAuditService().record("user_role.revoked", actor, assignment.user, assignment.role, scope_type=assignment.scope_type, scope_id=assignment.scope_id, metadata={"reason": reason})
            return assignment

    def suspend_assignment(self, actor, assignment, reason="", context=None):
        self._validate_operation_actor(actor, assignment, "access.assignments.suspend", context)
        with transaction.atomic():
            assignment = UserRoleAssignment.objects.select_for_update().get(pk=assignment.pk)
            if assignment.status != "active":
                raise AccessControlValidationError("Only active assignments can be suspended.")
            assignment.status = "suspended"
            assignment.save(update_fields=("status", "updated_at"))
            PermissionCacheService().invalidate_user(assignment.user_id)
            AuthorizationAuditService().record("user_role.suspended", actor, assignment.user, assignment.role, reason=reason)
            return assignment

    def restore_assignment(self, actor, assignment, context=None):
        self._validate_operation_actor(actor, assignment, "access.assignments.restore", context)
        with transaction.atomic():
            assignment = UserRoleAssignment.objects.select_for_update().get(pk=assignment.pk)
            if assignment.status != "suspended":
                raise AccessControlValidationError("Only suspended assignments can be restored.")
            if assignment.valid_until and assignment.valid_until <= timezone.now():
                raise AccessControlValidationError("Expired assignments cannot be restored.")
            assignment.status = "active"
            assignment.save(update_fields=("status", "updated_at"))
            PermissionCacheService().invalidate_user(assignment.user_id)
            AuthorizationAuditService().record("user_role.restored", actor, assignment.user, assignment.role)
            return assignment

    def expire_assignments(self):
        now = timezone.now()
        expired = list(UserRoleAssignment.objects.filter(status__in=("active", "suspended"), valid_until__lte=now).values_list("id", "user_id"))
        count = UserRoleAssignment.objects.filter(id__in=[item[0] for item in expired]).update(status="expired")
        PermissionCacheService().invalidate_users([item[1] for item in expired])
        return count
