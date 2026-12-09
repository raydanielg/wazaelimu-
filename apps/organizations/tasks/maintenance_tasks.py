from celery import shared_task
from django.utils import timezone

from apps.access_control.services.permission_cache_service import PermissionCacheService
from apps.organizations.models import (
    InstitutionInvitation,
    InstitutionMembership,
    OrganizationInvitation,
    OrganizationMembership,
)
from apps.organizations.services.hierarchy_service import HierarchyService
from apps.organizations.services.organization_audit_service import OrganizationAuditService


def expire_invitation_model(model, membership_model=None):
    now = timezone.now()
    count = 0
    for invitation in model.objects.filter(status="pending", expires_at__lt=now):
        invitation.status = "expired"
        invitation.save(update_fields=("status", "updated_at"))
        count += 1
    return count


@shared_task(name="organizations.expire_invitations")
def expire_organization_invitations():
    organizations = expire_invitation_model(OrganizationInvitation, OrganizationMembership)
    institutions = expire_invitation_model(InstitutionInvitation, InstitutionMembership)
    return {
        "organization_invitations_expired": organizations,
        "institution_invitations_expired": institutions,
    }


@shared_task(name="organizations.expire_verification_cases")
def expire_verification_cases():
    from apps.organizations.models import (
        InstitutionVerificationCase,
        LegalEntityVerificationCase,
        OrganizationVerificationCase,
    )

    now = timezone.now()
    result = {}
    for label, model in (
        ("organization", OrganizationVerificationCase),
        ("institution", InstitutionVerificationCase),
        ("legal_entity", LegalEntityVerificationCase),
    ):
        result[label] = model.objects.filter(
            status__in=("pending", "in_review", "changes_requested"), expires_at__lt=now
        ).update(status="expired", completed_at=now)
    return result


@shared_task(name="organizations.rebuild_permission_caches")
def rebuild_organization_permission_caches():
    user_ids = set(
        OrganizationMembership.objects.filter(status="active").values_list("user_id", flat=True)
    )
    user_ids.update(
        InstitutionMembership.objects.filter(status="active").values_list("user_id", flat=True)
    )
    PermissionCacheService().invalidate_users(user_ids)
    return {"users_invalidated": len(user_ids)}


@shared_task(name="organizations.validate_hierarchy_integrity")
def validate_organization_hierarchy_integrity():
    report = HierarchyService().integrity_report()
    OrganizationAuditService().record(
        "organization.hierarchy_validation_completed",
        actor=None,
        new_state={"valid": report["valid"], "finding_count": len(report["findings"])},
        metadata={"system_task": True},
    )
    return report


@shared_task(name="organizations.backfill_scope_assignments")
def backfill_organization_scope_assignments(dry_run=False):
    """Reconciles active memberships with RBAC assignments after controlled maintenance."""
    from apps.access_control.models import Role
    from apps.access_control.services.role_assignment_service import RoleAssignmentService
    from apps.organizations.constants import (
        INSTITUTION_ROLE_BY_MEMBERSHIP,
        ORGANIZATION_ROLE_BY_MEMBERSHIP,
    )

    created = 0
    examined = 0
    service = RoleAssignmentService()
    for membership in OrganizationMembership.objects.filter(
        status="active", rbac_assignment_reference__isnull=True
    ).select_related("user", "organization"):
        examined += 1
        if dry_run:
            continue
        role = Role.objects.filter(
            code=ORGANIZATION_ROLE_BY_MEMBERSHIP.get(membership.membership_type), is_active=True
        ).first()
        if role:
            assignment = service.assign_role_as_system(
                membership.user,
                role,
                scope_type="organization",
                scope_id=membership.organization_id,
                reason="module06 backfill",
                system_source="module06.backfill",
            )
            membership.rbac_assignment_reference = assignment.id
            membership.save(update_fields=("rbac_assignment_reference", "updated_at"))
            created += 1
    for membership in InstitutionMembership.objects.filter(
        status="active", rbac_assignment_reference__isnull=True
    ).select_related("user", "institution"):
        examined += 1
        if dry_run:
            continue
        role = Role.objects.filter(
            code=INSTITUTION_ROLE_BY_MEMBERSHIP.get(membership.membership_type), is_active=True
        ).first()
        if role:
            assignment = service.assign_role_as_system(
                membership.user,
                role,
                scope_type="institution",
                scope_id=membership.institution_id,
                reason="module06 backfill",
                system_source="module06.backfill",
            )
            membership.rbac_assignment_reference = assignment.id
            membership.save(update_fields=("rbac_assignment_reference", "updated_at"))
            created += 1
    return {"memberships_examined": examined, "assignments_created": created, "dry_run": dry_run}
