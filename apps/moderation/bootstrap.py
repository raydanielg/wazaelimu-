from django.db import transaction
from django.utils import timezone

from apps.access_control.models import Role
from apps.access_control.services.permission_service import PermissionService
from apps.access_control.services.role_service import RoleService
from apps.moderation.models import ModerationPolicyVersion, ReviewChecklist, ReviewChecklistItem

PERMISSIONS = [
    "moderation.queue.read",
    "moderation.queue.read_all",
    "moderation.cases.read_assigned",
    "moderation.cases.read_scoped",
    "moderation.history.read",
    "moderation.evidence.read_internal",
    "moderation.assignment.accept",
    "moderation.assignment.release",
    "moderation.review.start",
    "moderation.checklist.read",
    "moderation.checklist.respond",
    "moderation.evidence.create",
    "moderation.decision.approve",
    "moderation.decision.request_changes",
    "moderation.decision.reject",
    "moderation.assign",
    "moderation.reassign",
    "moderation.escalate",
    "moderation.policy.manage",
    "moderation.checklist.manage",
    "moderation.case.reopen",
    "moderation.report.read",
    "moderation.appeal.submit",
    "moderation.appeal.read_own",
    "moderation.appeal.review",
    "moderation.appeal.resolve",
    "moderation.rights_complaint.submit",
    "moderation.rights_complaint.read",
    "moderation.rights_complaint.assign",
    "moderation.rights_complaint.resolve",
    "moderation.takedown.restrict",
    "moderation.takedown.resolve",
    "moderation.takedown.restore",
]

BASELINE_ITEMS = [
    (
        "educational_relevance",
        "Educational relevance",
        "Verify subject, category, level, curriculum and audience fit.",
    ),
    (
        "quality_completeness",
        "Quality and completeness",
        "Verify readability/watchability, completeness and correct labelling.",
    ),
    (
        "media_safety",
        "Media safety",
        "Verify trusted malware scan, file validation and processing status.",
    ),
    (
        "rights_licensing",
        "Rights and licensing",
        "Assess ownership declaration and third-party licensing evidence.",
    ),
    (
        "policy_compliance",
        "Policy compliance",
        "Assess prohibited, harmful, deceptive or unlawful material under approved policy.",
    ),
    (
        "price_preview_description",
        "Price, preview and description",
        "Verify price, preview, cover and description accuracy.",
    ),
    (
        "privacy_personal_data",
        "Privacy and personal data",
        "Assess student information, personal data and identifiable images.",
    ),
    (
        "decision_evidence",
        "Decision evidence",
        "Record reason codes, evidence notes and decision evidence.",
    ),
]


def bootstrap_moderation():
    for code in PERMISSIONS:
        PermissionService().register_permission(
            {
                "code": code,
                "name": code.replace(".", " ").replace("_", " "),
                "description": "Module 11 moderation permission",
                "module_code": "moderation",
                "resource_type": "moderation",
                "action": "manage"
                if any(
                    x in code
                    for x in (
                        "assign",
                        "decision",
                        "resolve",
                        "restrict",
                        "restore",
                        "manage",
                        "respond",
                        "create",
                        "submit",
                        "accept",
                        "release",
                        "start",
                        "reopen",
                        "escalate",
                    )
                )
                else "view",
                "permission_category": "moderation",
                "is_system": True,
                "is_sensitive": any(
                    x in code for x in ("decision", "takedown", "policy", "assign", "resolve")
                ),
                "requires_mfa": False,
                "requires_recent_authentication": False,
                "merge_existing": True,
            },
            actor=None,
        )
    reviewer_excluded = {
        "moderation.assign",
        "moderation.reassign",
        "moderation.escalate",
        "moderation.policy.manage",
        "moderation.checklist.manage",
        "moderation.case.reopen",
        "moderation.report.read",
        "moderation.rights_complaint.assign",
        "moderation.rights_complaint.resolve",
        "moderation.takedown.restrict",
        "moderation.takedown.resolve",
        "moderation.takedown.restore",
    }
    reviewer_permissions = [p for p in PERMISSIONS if p not in reviewer_excluded]
    creator_permissions = ["moderation.appeal.submit", "moderation.appeal.read_own"]
    with transaction.atomic():
        role = Role.objects.filter(code="reviewer_moderator").first()
        if role:
            RoleService().assign_permissions(role, reviewer_permissions, actor=None)
        for rc in ("administrator", "super_administrator"):
            role = Role.objects.filter(code=rc).first()
            if role:
                RoleService().assign_permissions(role, PERMISSIONS, actor=None)
        creator_role = Role.objects.filter(code="creator").first()
        if creator_role:
            RoleService().assign_permissions(creator_role, creator_permissions, actor=None)
        policy, _ = ModerationPolicyVersion.objects.get_or_create(
            policy_code="baseline_resource_moderation",
            version_number=1,
            defaults={
                "name": "Baseline resource moderation policy",
                "description": "Development baseline checklist structure; legal/policy approval remains open.",
                "status": "active",
                "effective_from": timezone.now(),
                "approved_at": timezone.now(),
            },
        )
        checklist, _ = ReviewChecklist.objects.get_or_create(
            code="baseline_resource_review",
            version_number=1,
            defaults={
                "name": "Baseline resource review checklist",
                "policy_version": policy,
                "status": "active",
                "activated_at": timezone.now(),
            },
        )
        for order, (item_code, title, description) in enumerate(BASELINE_ITEMS, 1):
            ReviewChecklistItem.objects.get_or_create(
                checklist=checklist,
                item_code=item_code,
                defaults={
                    "title": title,
                    "description": description,
                    "response_type": "pass_fail_na",
                    "required": True,
                    "evidence_required": item_code in {"rights_licensing", "privacy_personal_data"},
                    "display_order": order,
                },
            )
    return {"permissions": len(PERMISSIONS), "checklist_items": len(BASELINE_ITEMS)}
