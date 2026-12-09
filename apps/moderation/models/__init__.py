import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

USER = settings.AUTH_USER_MODEL


class Base(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


def ref(prefix):
    return f"{prefix}-" + uuid.uuid4().hex[:18].upper()


def moderation_case_reference():
    return ref("MOD")


def moderation_appeal_reference():
    return ref("APP")


def rights_complaint_reference():
    return ref("RCP")


def takedown_case_reference():
    return ref("TDK")


class ModerationPolicyVersion(Base):
    policy_code = models.CharField(max_length=80, db_index=True)
    version_number = models.PositiveIntegerField()
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, default="draft", db_index=True)
    effective_from = models.DateTimeField(null=True, blank=True)
    effective_to = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("policy_code", "version_number"), name="moderation_policy_version_unique"
            ),
        )


class ReviewChecklist(Base):
    code = models.CharField(max_length=80, db_index=True)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    version_number = models.PositiveIntegerField(default=1)
    policy_version = models.ForeignKey(ModerationPolicyVersion, on_delete=models.PROTECT)
    resource_type_code = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=20, default="active", db_index=True)
    is_required = models.BooleanField(default=True)
    activated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("code", "version_number"), name="moderation_checklist_version_unique"
            ),
        )


class ReviewChecklistItem(Base):
    checklist = models.ForeignKey(ReviewChecklist, on_delete=models.CASCADE, related_name="items")
    item_code = models.CharField(max_length=80)
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    guidance = models.TextField(blank=True)
    response_type = models.CharField(max_length=30, default="pass_fail_na")
    required = models.BooleanField(default=True)
    evidence_required = models.BooleanField(default=False)
    display_order = models.PositiveIntegerField(default=0)
    severity = models.CharField(max_length=30, default="normal")
    status = models.CharField(max_length=20, default="active")

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("checklist", "item_code"), name="moderation_checklist_item_unique"
            ),
        )
        ordering = ("display_order", "item_code")


class ModerationCase(Base):
    case_reference = models.CharField(max_length=48, unique=True, default=moderation_case_reference)
    resource_id = models.UUIDField(db_index=True)
    resource_version_id = models.UUIDField(db_index=True)
    resource_submission_reference = models.CharField(max_length=160, db_index=True)
    owner_type = models.CharField(max_length=30, db_index=True)
    owner_reference = models.UUIDField(db_index=True)
    submitted_by_user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    policy_version = models.ForeignKey(ModerationPolicyVersion, on_delete=models.PROTECT)
    checklist = models.ForeignKey(ReviewChecklist, null=True, blank=True, on_delete=models.PROTECT)
    case_type = models.CharField(max_length=50, default="initial_resource_review", db_index=True)
    status = models.CharField(max_length=40, default="received", db_index=True)
    priority = models.CharField(max_length=20, default="normal", db_index=True)
    submission_received_at = models.DateTimeField(default=timezone.now)
    assigned_at = models.DateTimeField(null=True, blank=True)
    review_started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    reopened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    blocking_reason = models.CharField(max_length=180, blank=True)
    resource_sync_status = models.CharField(max_length=30, default="not_required", db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("resource_version_id", "resource_submission_reference"),
                name="moderation_case_submission_unique",
            ),
        )
        indexes = (
            models.Index(fields=("status", "priority", "submission_received_at")),
            models.Index(fields=("owner_type", "owner_reference", "status")),
        )


class ReviewAssignment(Base):
    moderation_case = models.ForeignKey(
        ModerationCase, on_delete=models.CASCADE, related_name="assignments"
    )
    reviewer_user = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="moderation_assignments"
    )
    assigned_by_user = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    assignment_type = models.CharField(max_length=30, default="primary")
    status = models.CharField(max_length=30, default="assigned", db_index=True)
    assigned_at = models.DateTimeField(default=timezone.now)
    accepted_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    unassigned_at = models.DateTimeField(null=True, blank=True)
    assignment_reason = models.CharField(max_length=240, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("moderation_case", "reviewer_user", "assignment_type"),
                name="moderation_assignment_unique",
                condition=~models.Q(status="released"),
            ),
        )
        indexes = (models.Index(fields=("reviewer_user", "status")),)


class ChecklistResponse(Base):
    moderation_case = models.ForeignKey(
        ModerationCase, on_delete=models.CASCADE, related_name="checklist_responses"
    )
    review_assignment = models.ForeignKey(
        ReviewAssignment, null=True, blank=True, on_delete=models.SET_NULL
    )
    checklist_item = models.ForeignKey(ReviewChecklistItem, on_delete=models.PROTECT)
    response_value = models.CharField(max_length=30)
    result = models.CharField(max_length=20, db_index=True)
    reviewer_comment = models.TextField(blank=True)
    completed_by_user = models.ForeignKey(USER, on_delete=models.PROTECT)
    completed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("moderation_case", "checklist_item"), name="moderation_response_unique"
            ),
        )


class ModerationEvidence(Base):
    moderation_case = models.ForeignKey(
        ModerationCase, on_delete=models.CASCADE, related_name="evidence"
    )
    checklist_response = models.ForeignKey(
        ChecklistResponse, null=True, blank=True, on_delete=models.SET_NULL
    )
    evidence_type = models.CharField(max_length=40, default="reviewer_note")
    reference_type = models.CharField(max_length=40, blank=True)
    reference_id = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)
    submitted_by_user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    visibility = models.CharField(max_length=30, default="internal", db_index=True)


class ModerationDecision(Base):
    moderation_case = models.ForeignKey(
        ModerationCase, on_delete=models.PROTECT, related_name="decisions"
    )
    decision_type = models.CharField(max_length=30, db_index=True)
    reason_code = models.CharField(max_length=80)
    decision_summary = models.TextField(blank=True)
    creator_feedback = models.TextField(blank=True)
    reviewer_user = models.ForeignKey(USER, on_delete=models.PROTECT)
    decision_policy_version = models.ForeignKey(ModerationPolicyVersion, on_delete=models.PROTECT)
    checklist_snapshot = models.JSONField(default=dict, blank=True)
    decided_at = models.DateTimeField(default=timezone.now)
    published_to_owner_at = models.DateTimeField(null=True, blank=True)
    resource_sync_status = models.CharField(max_length=30, default="pending", db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("moderation_case", "decision_type"), name="moderation_decision_type_unique"
            ),
        )

    def save(self, *args, **kwargs):
        if self.pk:
            original = ModerationDecision.objects.filter(pk=self.pk).first()
            if original:
                immutable_fields = (
                    "moderation_case_id",
                    "decision_type",
                    "reason_code",
                    "decision_summary",
                    "creator_feedback",
                    "reviewer_user_id",
                    "decision_policy_version_id",
                    "checklist_snapshot",
                    "decided_at",
                )
                changed = [
                    field
                    for field in immutable_fields
                    if getattr(original, field) != getattr(self, field)
                ]
                if changed:
                    from django.core.exceptions import ValidationError

                    raise ValidationError("Final moderation decisions are immutable.")
        return super().save(*args, **kwargs)


class ModerationFeedback(Base):
    moderation_case = models.ForeignKey(
        ModerationCase, on_delete=models.CASCADE, related_name="feedback"
    )
    moderation_decision = models.ForeignKey(
        ModerationDecision, null=True, blank=True, on_delete=models.SET_NULL
    )
    feedback_type = models.CharField(max_length=40, default="decision")
    title = models.CharField(max_length=180)
    message = models.TextField()
    correction_instructions = models.TextField(blank=True)
    visibility = models.CharField(max_length=30, default="creator")
    created_by_user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)


class ModerationHistory(Base):
    moderation_case = models.ForeignKey(
        ModerationCase, on_delete=models.CASCADE, related_name="history"
    )
    actor_user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=100, db_index=True)
    previous_state = models.CharField(max_length=40, blank=True)
    new_state = models.CharField(max_length=40, blank=True)
    reason_code = models.CharField(max_length=80, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now)
    correlation_id = models.CharField(max_length=100, blank=True)


class ModerationAppeal(Base):
    appeal_reference = models.CharField(
        max_length=48, unique=True, default=moderation_appeal_reference
    )
    moderation_case = models.ForeignKey(
        ModerationCase, on_delete=models.PROTECT, related_name="appeals"
    )
    moderation_decision = models.ForeignKey(ModerationDecision, on_delete=models.PROTECT)
    appellant_user = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="moderation_appeals"
    )
    appeal_reason = models.TextField()
    supporting_evidence_reference = models.CharField(max_length=240, blank=True)
    status = models.CharField(max_length=30, default="submitted", db_index=True)
    assigned_reviewer_user = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    resolution_type = models.CharField(max_length=30, blank=True)
    resolution_reason = models.TextField(blank=True)
    submitted_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)


class RightsComplaint(Base):
    complaint_reference = models.CharField(
        max_length=48, unique=True, default=rights_complaint_reference
    )
    resource_id = models.UUIDField(db_index=True)
    resource_version_id = models.UUIDField(null=True, blank=True)
    complainant_type = models.CharField(max_length=40, default="external")
    complainant_name = models.CharField(max_length=180)
    contact_reference = models.CharField(max_length=180)
    complaint_summary = models.TextField()
    rights_claim_type = models.CharField(max_length=60, default="copyright")
    work_identification = models.TextField()
    evidence_reference = models.CharField(max_length=240, blank=True)
    status = models.CharField(max_length=30, default="received", db_index=True)
    received_at = models.DateTimeField(default=timezone.now)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    assigned_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_code = models.CharField(max_length=80, blank=True)
    resolution_summary = models.TextField(blank=True)


class TakedownCase(Base):
    case_reference = models.CharField(max_length=48, unique=True, default=takedown_case_reference)
    rights_complaint = models.ForeignKey(
        RightsComplaint, null=True, blank=True, on_delete=models.SET_NULL
    )
    resource_id = models.UUIDField(db_index=True)
    resource_version_id = models.UUIDField(null=True, blank=True)
    request_type = models.CharField(max_length=50, default="rights_complaint")
    urgency = models.CharField(max_length=20, default="normal")
    status = models.CharField(max_length=30, default="open", db_index=True)
    restriction_status = models.CharField(max_length=30, default="none", db_index=True)
    prior_lifecycle_status = models.CharField(max_length=30, blank=True)
    decision_reference = models.CharField(max_length=100, blank=True)
    decided_by_user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    restricted_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_reason = models.TextField(blank=True)


class ModerationEvent(Base):
    event_type = models.CharField(max_length=100, db_index=True)
    moderation_case = models.ForeignKey(
        ModerationCase, null=True, blank=True, on_delete=models.CASCADE
    )
    actor = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    payload = models.JSONField(default=dict, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    dispatch_status = models.CharField(max_length=30, default="recorded", db_index=True)
