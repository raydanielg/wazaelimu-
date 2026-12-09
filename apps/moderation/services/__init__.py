import uuid

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.access_control.services.authorization_service import AuthorizationService
from apps.creators.models import CreatorProfile
from apps.education_structure.models import EducationLevel, ResourceCategory, Subject
from apps.media_management.models import MediaAsset, MediaQuarantineRecord
from apps.moderation.models import (
    ChecklistResponse,
    ModerationAppeal,
    ModerationCase,
    ModerationDecision,
    ModerationEvent,
    ModerationFeedback,
    ModerationHistory,
    ModerationPolicyVersion,
    ReviewAssignment,
    ReviewChecklist,
    RightsComplaint,
    TakedownCase,
)
from apps.resources.models import Resource, ResourceSubmission


def authz(user, permission, context=None):
    return AuthorizationService().has_permission(user, permission, context)


def require(user, permission, context=None):
    if not authz(user, permission, context):
        raise PermissionDenied("Permission denied.")


def history(case, actor, action, previous="", new="", reason="", metadata=None):
    return ModerationHistory.objects.create(
        moderation_case=case,
        actor_user=actor,
        action=action,
        previous_state=previous,
        new_state=new,
        reason_code=reason,
        metadata=metadata or {},
        correlation_id=case.correlation_id,
    )


def event(case, actor, event_type, payload=None):
    return ModerationEvent.objects.create(
        moderation_case=case,
        actor=actor,
        event_type=event_type,
        payload=payload or {},
        correlation_id=case.correlation_id if case else "",
    )


class IntakeService:
    def dependency_state(self, resource, version):
        taxonomy_valid = (
            ResourceCategory.objects.filter(
                id=resource.primary_category_id, status="active"
            ).exists()
            and EducationLevel.objects.filter(
                id=resource.education_level_id, status="active"
            ).exists()
            and Subject.objects.filter(id=resource.primary_subject_id, status="active").exists()
        )
        owner_valid = True
        if resource.owner_type == "creator":
            owner_valid = CreatorProfile.objects.filter(
                id=resource.owner_id,
                verification_status="verified",
                application_status="approved",
                operational_status="active",
            ).exists()
        rights_valid = bool(version.rights_snapshot) and (
            resource.rights_status == "declared"
            or resource.rights_declarations.filter(resource_version=version).exists()
        )
        if not taxonomy_valid:
            return "validation_failed", "taxonomy_reference_invalid_or_inactive"
        if not owner_valid:
            return "validation_failed", "owner_reference_invalid_or_inactive"
        if not rights_valid:
            return "validation_failed", "rights_declaration_missing"
        original = version.media_references.filter(media_role="original_content").first()
        if not original:
            return "validation_failed", "original_media_missing"
        asset = MediaAsset.objects.filter(id=original.media_asset_id).first()
        if not asset:
            return "validation_failed", "media_not_safe_or_ready"
        quarantined = MediaQuarantineRecord.objects.filter(
            media_asset=asset, quarantine_status="active"
        ).exists()
        if (
            quarantined
            or asset.security_status in {"infected", "suspicious", "failed", "quarantined"}
            or asset.lifecycle_status in {"quarantined", "rejected"}
        ):
            return "validation_failed", "media_not_safe_or_ready"
        if (
            asset.security_status != "clean"
            or asset.lifecycle_status != "ready"
            or asset.processing_status != "completed"
        ):
            return "validation_pending", "media_security_or_processing_pending"
        return "queued", ""

    def refresh_validation(self, case):
        if case.status not in {"validation_pending", "validation_failed"}:
            return case
        from apps.resources.models import ResourceVersion

        version = ResourceVersion.objects.filter(id=case.resource_version_id).first()
        resource = Resource.objects.filter(id=case.resource_id).first()
        if not version or not resource:
            return case
        state, blocking = self.dependency_state(resource, version)
        if state != case.status or blocking != case.blocking_reason:
            previous = case.status
            case.status = state
            case.blocking_reason = blocking
            case.save(update_fields=("status", "blocking_reason", "updated_at"))
            history(case, None, "moderation.case.validation_refreshed", previous, state, blocking)
            if state == "queued":
                event(
                    case,
                    None,
                    "moderation.case.queued",
                    {"submission_reference": case.resource_submission_reference},
                )
        return case

    @transaction.atomic
    def intake_submission(self, submission_id):
        submission = (
            ResourceSubmission.objects.select_related(
                "resource", "resource_version", "submitted_by"
            )
            .filter(id=submission_id)
            .first()
        )
        if not submission:
            raise ValidationError("Resource submission does not exist.")
        existing = ModerationCase.objects.filter(
            resource_version_id=submission.resource_version_id,
            resource_submission_reference=submission.submission_reference,
        ).first()
        if existing:
            return self.refresh_validation(existing)
        resource = submission.resource
        version = submission.resource_version
        if version.resource_id != resource.id or version.version_status not in {
            "submitted",
            "under_review",
        }:
            raise ValidationError("Resource version is not eligible for moderation intake.")
        case_state, blocking = self.dependency_state(resource, version)
        policy = (
            ModerationPolicyVersion.objects.filter(status="active")
            .order_by("-version_number")
            .first()
        )
        if not policy:
            raise ValidationError("No active moderation policy exists.")
        checklist = (
            ReviewChecklist.objects.filter(policy_version=policy, status="active", is_required=True)
            .order_by("-version_number")
            .first()
        )
        case = ModerationCase.objects.create(
            resource_id=resource.id,
            resource_version_id=version.id,
            resource_submission_reference=submission.submission_reference,
            owner_type=resource.owner_type,
            owner_reference=resource.owner_id,
            submitted_by_user=submission.submitted_by,
            policy_version=policy,
            checklist=checklist,
            status=case_state,
            blocking_reason=blocking,
            correlation_id=f"mod-{uuid.uuid4().hex[:16]}",
        )
        submission.moderation_case_reference = case.case_reference
        submission.save(update_fields=("moderation_case_reference",))
        history(case, None, "moderation.case.received", "", case_state, blocking)
        event(
            case,
            None,
            "moderation.case.received",
            {"submission_reference": submission.submission_reference},
        )
        if case_state == "queued":
            event(
                case,
                None,
                "moderation.case.queued",
                {"submission_reference": submission.submission_reference},
            )
        return case


class AssignmentService:
    def eligible_reviewer(self, reviewer, case):
        return bool(
            reviewer
            and reviewer.is_active
            and reviewer.id != case.submitted_by_user_id
            and authz(reviewer, "moderation.review.start")
        )

    @transaction.atomic
    def assign(self, actor, case, reviewer, reason="", context=None):
        require(actor, "moderation.assign", context)
        locked = ModerationCase.objects.select_for_update().get(id=case.id)
        if locked.status in {"approved", "rejected", "closed"}:
            raise ValidationError("Completed cases cannot be assigned without reopening.")
        if not self.eligible_reviewer(reviewer, locked):
            raise PermissionDenied(
                "Reviewer is inactive, unauthorized or conflicted by self-review."
            )
        assignment, _ = ReviewAssignment.objects.get_or_create(
            moderation_case=locked,
            reviewer_user=reviewer,
            assignment_type="primary",
            defaults={"assigned_by_user": actor, "assignment_reason": reason},
        )
        if locked.status == "queued":
            locked.status = "assigned"
        locked.assigned_at = timezone.now()
        locked.save(update_fields=("status", "assigned_at", "updated_at"))
        history(
            locked,
            actor,
            "moderation.case.assigned",
            "",
            locked.status,
            metadata={"reviewer": str(reviewer.id)},
        )
        event(locked, actor, "moderation.case.assigned", {"reviewer_user_id": str(reviewer.id)})
        return assignment

    def assigned_assignment(self, user, case):
        return (
            ReviewAssignment.objects.filter(moderation_case=case, reviewer_user=user)
            .exclude(status="released")
            .first()
        )

    def accept_or_start(self, user, case, start=False):
        assignment = self.assigned_assignment(user, case)
        if not assignment:
            raise PermissionDenied("Case is not assigned to this reviewer.")
        assignment.accepted_at = assignment.accepted_at or timezone.now()
        assignment.status = "accepted"
        if start:
            require(user, "moderation.review.start")
            assignment.started_at = assignment.started_at or timezone.now()
            assignment.status = "in_review"
            previous = case.status
            case.status = "in_review"
            case.review_started_at = case.review_started_at or timezone.now()
            case.save(update_fields=("status", "review_started_at", "updated_at"))
            history(case, user, "moderation.review.started", previous, case.status)
            event(case, user, "moderation.review.started")
        assignment.save()
        return assignment

    def release(self, user, case):
        assignment = self.assigned_assignment(user, case)
        if not assignment:
            raise PermissionDenied("Case is not assigned to this reviewer.")
        assignment.status = "released"
        assignment.unassigned_at = timezone.now()
        assignment.save()
        if case.status in {"assigned", "in_review"}:
            previous = case.status
            case.status = "queued"
            case.save(update_fields=("status", "updated_at"))
            history(case, user, "moderation.assignment.released", previous, "queued")
        return assignment


class ChecklistService:
    def respond(self, user, case, item, value, comment=""):
        require(user, "moderation.checklist.respond")
        assignment = AssignmentService().assigned_assignment(user, case)
        if not assignment:
            raise PermissionDenied("Only the assigned reviewer can complete checklist responses.")
        if case.status not in {"assigned", "in_review", "awaiting_internal_evidence"}:
            raise ValidationError("Case is not open for checklist responses.")
        if item.checklist_id != case.checklist_id:
            raise ValidationError("Checklist item does not belong to the case checklist.")
        value = value.lower()
        allowed = {"pass", "fail", "na"}
        if value not in allowed:
            raise ValidationError("Unsupported checklist response.")
        if value == "na" and item.required:
            raise ValidationError("Required checklist items cannot be marked N/A.")
        if value == "fail" and not comment.strip():
            raise ValidationError("Failed checklist items require an explanation.")
        response, _ = ChecklistResponse.objects.update_or_create(
            moderation_case=case,
            checklist_item=item,
            defaults={
                "review_assignment": assignment,
                "response_value": value,
                "result": value,
                "reviewer_comment": comment,
                "completed_by_user": user,
                "completed_at": timezone.now(),
            },
        )
        history(
            case,
            user,
            "moderation.checklist.response",
            metadata={"item": item.item_code, "result": value},
        )
        return response

    def completion_errors(self, case):
        errors = []
        items = case.checklist.items.filter(status="active") if case.checklist else []
        responses = {str(r.checklist_item_id): r for r in case.checklist_responses.all()}
        for item in items:
            response = responses.get(str(item.id))
            if item.required and not response:
                errors.append(f"missing:{item.item_code}")
            elif (
                response
                and item.evidence_required
                and not case.evidence.filter(checklist_response=response).exists()
            ):
                errors.append(f"evidence_missing:{item.item_code}")
        return errors


class DecisionService:
    outcome_map = {
        "approve": "approved",
        "request_changes": "changes_requested",
        "reject": "rejected",
    }
    event_map = {
        "approve": "moderation.decision.approved",
        "request_changes": "moderation.decision.changes_requested",
        "reject": "moderation.decision.rejected",
    }
    resource_map = {
        "approve": "approved",
        "request_changes": "changes_requested",
        "reject": "rejected",
    }

    @transaction.atomic
    def decide(
        self,
        user,
        case,
        outcome,
        reason_code,
        summary="",
        feedback="",
        corrections="",
        context=None,
    ):
        permission = f"moderation.decision.{outcome}"
        require(user, permission, context)
        case = ModerationCase.objects.select_for_update().get(id=case.id)
        if user.id == case.submitted_by_user_id:
            raise PermissionDenied("Reviewers cannot decide their own submitted content.")
        assignment = AssignmentService().assigned_assignment(user, case)
        if not assignment:
            raise PermissionDenied("Only the assigned reviewer can decide this case.")
        if case.status not in {"in_review", "assigned", "awaiting_internal_evidence"}:
            raise ValidationError("Case is not in a decidable state.")
        if ModerationDecision.objects.filter(moderation_case=case).exists():
            raise ValidationError("A final moderation decision already exists.")
        errors = ChecklistService().completion_errors(case)
        if errors:
            raise ValidationError({"checklist": errors})
        if outcome in {"request_changes", "reject"} and not (reason_code and feedback.strip()):
            raise ValidationError("Reason code and creator feedback are required.")
        if outcome == "request_changes" and not corrections.strip():
            raise ValidationError("Actionable correction instructions are required.")
        snapshot = {
            "checklist": case.checklist.code if case.checklist else "",
            "version": case.checklist.version_number if case.checklist else 0,
            "responses": list(
                case.checklist_responses.values(
                    "checklist_item__item_code", "result", "reviewer_comment"
                )
            ),
        }
        decision = ModerationDecision.objects.create(
            moderation_case=case,
            decision_type=outcome,
            reason_code=reason_code,
            decision_summary=summary,
            creator_feedback=feedback,
            reviewer_user=user,
            decision_policy_version=case.policy_version,
            checklist_snapshot=snapshot,
        )
        ModerationFeedback.objects.create(
            moderation_case=case,
            moderation_decision=decision,
            title=f"Moderation {outcome.replace('_', ' ')}",
            message=feedback or summary or "Resource review completed.",
            correction_instructions=corrections,
            visibility="creator",
            created_by_user=user,
        )
        previous = case.status
        case.status = self.outcome_map[outcome]
        case.completed_at = timezone.now()
        case.resource_sync_status = "pending"
        case.save(update_fields=("status", "completed_at", "resource_sync_status", "updated_at"))
        assignment.status = "completed"
        assignment.completed_at = timezone.now()
        assignment.save(update_fields=("status", "completed_at"))
        history(case, user, self.event_map[outcome], previous, case.status, reason_code)
        event(
            case,
            user,
            self.event_map[outcome],
            {"decision_id": str(decision.id), "decision_type": outcome},
        )
        return decision

    def synchronize_resource(self, decision, raise_errors=False):
        try:
            submission = ResourceSubmission.objects.filter(
                submission_reference=decision.moderation_case.resource_submission_reference
            ).first()
            if not submission:
                raise ValidationError("Resource submission missing.")
            from apps.resources.services import SubmissionService

            if submission.submission_status == "submitted":
                SubmissionService().apply_moderation_status(
                    submission,
                    "under_review",
                    callback_event_id=f"moderation-decision-{decision.id}-under-review",
                )
            SubmissionService().apply_moderation_status(
                submission,
                self.resource_map[decision.decision_type],
                callback_event_id=f"moderation-decision-{decision.id}-final",
            )
            decision.resource_sync_status = "synchronized"
            decision.moderation_case.resource_sync_status = "synchronized"
        except Exception:
            decision.resource_sync_status = "failed"
            decision.moderation_case.resource_sync_status = "failed"
            if raise_errors:
                decision.save(update_fields=("resource_sync_status",))
                decision.moderation_case.save(update_fields=("resource_sync_status", "updated_at"))
                raise
        decision.save(update_fields=("resource_sync_status",))
        decision.moderation_case.save(update_fields=("resource_sync_status", "updated_at"))
        return decision


class AppealService:
    def submit(self, user, case, decision, reason, evidence_reference=""):
        require(user, "moderation.appeal.submit")
        if case.submitted_by_user_id != user.id:
            raise PermissionDenied("Only the submitting owner may appeal this decision.")
        if decision.moderation_case_id != case.id or decision.decision_type not in {
            "reject",
            "request_changes",
        }:
            raise ValidationError("Decision is not eligible for appeal under the baseline policy.")
        if ModerationAppeal.objects.filter(
            moderation_decision=decision,
            status__in={"submitted", "accepted_for_review", "under_review"},
        ).exists():
            raise ValidationError("An active appeal already exists for this decision.")
        appeal = ModerationAppeal.objects.create(
            moderation_case=case,
            moderation_decision=decision,
            appellant_user=user,
            appeal_reason=reason,
            supporting_evidence_reference=evidence_reference,
        )
        history(case, user, "moderation.appeal.submitted", metadata={"appeal": str(appeal.id)})
        event(
            case, user, "moderation.appeal.submitted", {"appeal_reference": appeal.appeal_reference}
        )
        return appeal

    def resolve(self, reviewer, appeal, resolution, reason, context=None):
        require(reviewer, "moderation.appeal.resolve", context)
        if reviewer.id == appeal.moderation_decision.reviewer_user_id:
            raise PermissionDenied(
                "The original reviewer cannot independently resolve the challenged decision."
            )
        if resolution not in {"upheld", "overturned", "partially_overturned"}:
            raise ValidationError("Unsupported appeal resolution.")
        appeal.status = resolution
        appeal.resolution_type = resolution
        appeal.resolution_reason = reason
        appeal.assigned_reviewer_user = reviewer
        appeal.resolved_at = timezone.now()
        appeal.save()
        history(
            appeal.moderation_case,
            reviewer,
            "moderation.appeal.resolved",
            metadata={"resolution": resolution},
        )
        event(
            appeal.moderation_case,
            reviewer,
            "moderation.appeal.resolved",
            {"resolution": resolution},
        )
        return appeal


class RightsTakedownService:
    def submit_complaint(self, user, data):
        resource = Resource.objects.filter(id=data.get("resource_id")).first()
        if not resource:
            raise ValidationError("Resource does not exist.")
        required = [
            "complainant_name",
            "contact_reference",
            "complaint_summary",
            "work_identification",
        ]
        if any(not str(data.get(x, "")).strip() for x in required):
            raise ValidationError(
                "Complaint name, contact, summary and work identification are required."
            )
        version_id = data.get("resource_version_id")
        if version_id and not resource.versions.filter(id=version_id).exists():
            raise ValidationError("Resource version does not belong to the referenced resource.")
        duplicate = RightsComplaint.objects.filter(
            resource_id=resource.id,
            contact_reference=data["contact_reference"],
            work_identification=data["work_identification"],
        ).exclude(status="resolved")
        if duplicate.exists():
            raise ValidationError(
                "An active duplicate complaint already exists for this contact and work."
            )
        complaint = RightsComplaint.objects.create(
            resource_id=resource.id,
            resource_version_id=version_id,
            complainant_name=data["complainant_name"],
            contact_reference=data["contact_reference"],
            complaint_summary=data["complaint_summary"],
            work_identification=data["work_identification"],
            rights_claim_type=data.get("rights_claim_type", "copyright"),
            evidence_reference=data.get("evidence_reference", ""),
        )
        ModerationEvent.objects.create(
            event_type="moderation.rights_complaint.received",
            actor=user,
            payload={
                "complaint_reference": complaint.complaint_reference,
                "resource_id": str(resource.id),
            },
        )
        return complaint

    def open_takedown(
        self, actor, complaint=None, resource_id=None, urgency="normal", context=None
    ):
        require(actor, "moderation.rights_complaint.resolve", context)
        rid = complaint.resource_id if complaint else resource_id
        case = TakedownCase.objects.create(
            rights_complaint=complaint,
            resource_id=rid,
            resource_version_id=complaint.resource_version_id if complaint else None,
            urgency=urgency,
        )
        ModerationEvent.objects.create(
            event_type="moderation.takedown.opened",
            actor=actor,
            payload={"takedown_reference": case.case_reference, "resource_id": str(rid)},
        )
        return case

    @transaction.atomic
    def restrict(self, actor, case, reason, context=None):
        require(actor, "moderation.takedown.restrict", context)
        if not reason.strip():
            raise ValidationError("Restriction reason is required.")
        locked = TakedownCase.objects.select_for_update().get(id=case.id)
        resource = Resource.objects.select_for_update().filter(id=locked.resource_id).first()
        if not resource:
            raise ValidationError("Takedown resource reference is missing.")
        from apps.resources.services import PublicationService

        if resource.lifecycle_status in {"published", "approved"}:
            locked.prior_lifecycle_status = resource.lifecycle_status
            PublicationService().suspend(
                actor, resource, reason=f"takedown:{locked.case_reference}:{reason}"
            )
        elif resource.lifecycle_status != "suspended":
            raise ValidationError(
                "Only published, approved or already suspended resources can be restricted."
            )
        locked.restriction_status = "restricted"
        locked.restricted_at = timezone.now()
        locked.decided_by_user = actor
        locked.resolution_reason = reason
        locked.status = "restricted"
        locked.save()
        ModerationEvent.objects.create(
            event_type="moderation.resource.suspension_requested",
            actor=actor,
            payload={
                "takedown_reference": locked.case_reference,
                "resource_id": str(locked.resource_id),
                "reason": reason,
            },
        )
        return locked

    @transaction.atomic
    def resolve(self, actor, case, reason, context=None):
        require(actor, "moderation.takedown.resolve", context)
        if not reason.strip():
            raise ValidationError("Resolution reason is required.")
        locked = TakedownCase.objects.select_for_update().get(id=case.id)
        locked.status = "resolved"
        locked.resolved_at = locked.resolved_at or timezone.now()
        locked.resolution_reason = reason
        locked.decided_by_user = actor
        locked.save()
        if locked.rights_complaint:
            locked.rights_complaint.status = "resolved"
            locked.rights_complaint.resolved_at = locked.resolved_at
            locked.rights_complaint.resolution_code = "takedown_resolved"
            locked.rights_complaint.resolution_summary = reason
            locked.rights_complaint.save()
        ModerationEvent.objects.create(
            event_type="moderation.takedown.resolved",
            actor=actor,
            payload={
                "takedown_reference": locked.case_reference,
                "resource_id": str(locked.resource_id),
            },
        )
        return locked

    @transaction.atomic
    def restore(self, actor, case, reason="", context=None):
        require(actor, "moderation.takedown.restore", context)
        locked = TakedownCase.objects.select_for_update().get(id=case.id)
        if locked.restriction_status != "restricted":
            raise ValidationError("Only restricted resources can be restored.")
        resource = Resource.objects.select_for_update().filter(id=locked.resource_id).first()
        if not resource:
            raise ValidationError("Takedown resource reference is missing.")
        from apps.resources.services import PublicationService

        PublicationService().restore_from_moderation(
            actor,
            resource,
            reason=reason or f"takedown restore:{locked.case_reference}",
            target_lifecycle=locked.prior_lifecycle_status or "approved",
        )
        locked.restriction_status = "restored"
        locked.status = "resolved"
        locked.resolved_at = timezone.now()
        locked.resolution_reason = reason or locked.resolution_reason
        locked.decided_by_user = actor
        locked.save()
        ModerationEvent.objects.create(
            event_type="moderation.takedown.restored",
            actor=actor,
            payload={
                "takedown_reference": locked.case_reference,
                "resource_id": str(locked.resource_id),
            },
        )
        return locked


class ReportingService:
    def overview(self):
        active_statuses = [
            "received",
            "validation_pending",
            "queued",
            "assigned",
            "in_review",
            "awaiting_internal_evidence",
            "awaiting_creator_information",
            "reopened",
        ]
        cases = ModerationCase.objects.all()
        return {
            "total_cases": cases.count(),
            "active_cases": cases.filter(status__in=active_statuses).count(),
            "unassigned_cases": cases.filter(status="queued").count(),
            "in_review_cases": cases.filter(status="in_review").count(),
            "validation_failed_cases": cases.filter(status="validation_failed").count(),
            "approved_cases": cases.filter(status="approved").count(),
            "changes_requested_cases": cases.filter(status="changes_requested").count(),
            "rejected_cases": cases.filter(status="rejected").count(),
            "pending_sync_decisions": ModerationDecision.objects.filter(
                resource_sync_status="pending"
            ).count(),
            "failed_sync_decisions": ModerationDecision.objects.filter(
                resource_sync_status="failed"
            ).count(),
            "active_appeals": ModerationAppeal.objects.filter(
                status__in=("submitted", "accepted_for_review", "under_review")
            ).count(),
            "open_rights_complaints": RightsComplaint.objects.exclude(status="resolved").count(),
            "open_takedowns": TakedownCase.objects.exclude(status="resolved").count(),
        }


class PolicyChecklistService:
    @transaction.atomic
    def activate_policy(self, actor, policy, context=None):
        require(actor, "moderation.policy.manage", context)
        locked = ModerationPolicyVersion.objects.select_for_update().get(id=policy.id)
        if locked.status == "active":
            return locked
        if locked.status not in {"draft", "approved"}:
            raise ValidationError("Only draft or approved policy versions can be activated.")
        ModerationPolicyVersion.objects.filter(
            policy_code=locked.policy_code, status="active"
        ).exclude(id=locked.id).update(status="superseded")
        locked.status = "active"
        locked.effective_from = locked.effective_from or timezone.now()
        locked.approved_by = locked.approved_by or actor
        locked.approved_at = locked.approved_at or timezone.now()
        locked.save()
        return locked

    @transaction.atomic
    def create_draft_checklist(self, actor, data, context=None):
        require(actor, "moderation.checklist.manage", context)
        policy = ModerationPolicyVersion.objects.filter(id=data.get("policy_version_id")).first()
        if not policy:
            raise ValidationError("Policy version does not exist.")
        return ReviewChecklist.objects.create(
            code=data.get("code", ""),
            name=data.get("name", ""),
            description=data.get("description", ""),
            version_number=int(data.get("version_number", 1)),
            policy_version=policy,
            resource_type_code=data.get("resource_type_code", ""),
            status="draft",
            is_required=bool(data.get("is_required", True)),
        )

    @transaction.atomic
    def activate_checklist(self, actor, checklist, context=None):
        require(actor, "moderation.checklist.manage", context)
        locked = ReviewChecklist.objects.select_for_update().get(id=checklist.id)
        if locked.status == "active":
            return locked
        if locked.policy_version.status != "active":
            raise ValidationError(
                "Checklist policy version must be active before checklist activation."
            )
        if not locked.items.filter(status="active").exists():
            raise ValidationError("A checklist cannot be activated without active items.")
        ReviewChecklist.objects.filter(code=locked.code, status="active").exclude(
            id=locked.id
        ).update(status="superseded")
        locked.status = "active"
        locked.activated_at = timezone.now()
        locked.save()
        return locked

    @transaction.atomic
    def add_item(self, actor, checklist, data, context=None):
        require(actor, "moderation.checklist.manage", context)
        locked = ReviewChecklist.objects.select_for_update().get(id=checklist.id)
        if locked.status == "active":
            raise ValidationError(
                "Active checklists are immutable; create a new checklist version."
            )
        from apps.moderation.models import ReviewChecklistItem

        return ReviewChecklistItem.objects.create(
            checklist=locked,
            item_code=data.get("item_code", ""),
            title=data.get("title", ""),
            description=data.get("description", ""),
            guidance=data.get("guidance", ""),
            response_type=data.get("response_type", "pass_fail_na"),
            required=bool(data.get("required", True)),
            evidence_required=bool(data.get("evidence_required", False)),
            display_order=int(data.get("display_order", 0)),
            severity=data.get("severity", "normal"),
        )
