from django.db import transaction
from django.utils import timezone

from apps.access_control.exceptions import (
    ApprovalError,
    PermissionDeniedError,
)
from apps.access_control.models import RoleAssignmentApproval
from apps.access_control.services.authorization_audit_service import AuthorizationAuditService
from apps.access_control.services.authorization_service import AuthorizationService
from apps.access_control.services.permission_cache_service import PermissionCacheService


class ApprovalService:
    def get_pending(self, approval_id):
        return RoleAssignmentApproval.objects.select_related("assignment", "assignment__role", "assignment__user").filter(pk=approval_id).first()

    def validate_reviewer(self, actor, approval, permission, context=None):
        if not AuthorizationService().has_permission(actor, permission, context):
            raise PermissionDeniedError("You do not have permission to review this assignment.")
        if approval.requested_by_id == actor.id:
            raise ApprovalError("The requester cannot approve their own privileged assignment request.")

    def approve(self, actor, approval, reason="", context=None):
        self.validate_reviewer(actor, approval, "access.approvals.approve", context)
        with transaction.atomic():
            approval = RoleAssignmentApproval.objects.select_for_update().select_related("assignment", "assignment__role", "assignment__user").get(pk=approval.pk)
            if approval.decision != "pending":
                raise ApprovalError("Only pending approvals can be approved.")
            if approval.expires_at and approval.expires_at <= timezone.now():
                raise ApprovalError("Expired approval requests cannot be approved.")
            assignment = approval.assignment
            if assignment.status != "pending":
                raise ApprovalError("The assignment is no longer pending.")
            if not assignment.role.is_active or not assignment.user.is_active or assignment.user.account_status != "active":
                raise ApprovalError("The target user or role is no longer eligible.")
            now = timezone.now()
            approval.decision = "approved"
            approval.reviewed_by = actor
            approval.reviewed_at = now
            approval.decision_reason = reason
            approval.save(update_fields=("decision", "reviewed_by", "reviewed_at", "decision_reason", "updated_at"))
            assignment.status = "active"
            assignment.approval_status = "approved"
            assignment.activated_at = now
            assignment.save(update_fields=("status", "approval_status", "activated_at", "updated_at"))
            PermissionCacheService().invalidate_user(assignment.user_id)
            AuthorizationAuditService().record("user_role.assignment_approved", actor, assignment.user, assignment.role, scope_type=assignment.scope_type, scope_id=assignment.scope_id)
            return assignment

    def reject(self, actor, approval, reason="", context=None):
        self.validate_reviewer(actor, approval, "access.approvals.reject", context)
        with transaction.atomic():
            approval = RoleAssignmentApproval.objects.select_for_update().select_related("assignment", "assignment__role", "assignment__user").get(pk=approval.pk)
            if approval.decision != "pending":
                raise ApprovalError("Only pending approvals can be rejected.")
            now = timezone.now()
            approval.decision = "rejected"
            approval.reviewed_by = actor
            approval.reviewed_at = now
            approval.decision_reason = reason
            approval.save(update_fields=("decision", "reviewed_by", "reviewed_at", "decision_reason", "updated_at"))
            assignment = approval.assignment
            assignment.status = "rejected"
            assignment.approval_status = "rejected"
            assignment.save(update_fields=("status", "approval_status", "updated_at"))
            PermissionCacheService().invalidate_user(assignment.user_id)
            AuthorizationAuditService().record("user_role.assignment_rejected", actor, assignment.user, assignment.role)
            return assignment
