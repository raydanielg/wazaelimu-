from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.identity.models import User
from apps.moderation.models import (
    ChecklistResponse,
    ModerationAppeal,
    ModerationCase,
    ModerationDecision,
    ModerationEvidence,
    ModerationFeedback,
    ModerationHistory,
    ModerationPolicyVersion,
    ReviewAssignment,
    ReviewChecklist,
    ReviewChecklistItem,
    RightsComplaint,
    TakedownCase,
)
from apps.moderation.services import (
    AppealService,
    AssignmentService,
    ChecklistService,
    DecisionService,
    IntakeService,
    PolicyChecklistService,
    ReportingService,
    RightsTakedownService,
    require,
)
from apps.moderation.tasks import synchronize_moderation_decision_task


class EmptySerializer(serializers.Serializer):
    pass


class Base(APIView):
    serializer_class = EmptySerializer
    permission_classes = (IsAuthenticated,)

    def get_serializer(self, *args, **kwargs):
        return self.serializer_class(*args, **kwargs)


def paginate(req, qs, ser):
    p = StandardResultsPagination()
    return p.get_paginated_response(ser(p.paginate_queryset(qs, req), many=True).data)


class CaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModerationCase
        fields = (
            "id",
            "case_reference",
            "resource_id",
            "resource_version_id",
            "resource_submission_reference",
            "owner_type",
            "owner_reference",
            "case_type",
            "status",
            "priority",
            "submission_received_at",
            "assigned_at",
            "review_started_at",
            "completed_at",
            "blocking_reason",
            "resource_sync_status",
            "created_at",
        )


class AssignmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReviewAssignment
        fields = (
            "id",
            "reviewer_user",
            "assignment_type",
            "status",
            "assigned_at",
            "accepted_at",
            "started_at",
            "completed_at",
            "assignment_reason",
        )


class ItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReviewChecklistItem
        fields = (
            "id",
            "item_code",
            "title",
            "description",
            "guidance",
            "response_type",
            "required",
            "evidence_required",
            "display_order",
            "severity",
        )


class ResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChecklistResponse
        fields = (
            "id",
            "checklist_item",
            "response_value",
            "result",
            "reviewer_comment",
            "completed_at",
        )


class EvidenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModerationEvidence
        fields = (
            "id",
            "evidence_type",
            "reference_type",
            "reference_id",
            "description",
            "visibility",
            "created_at",
        )


class DecisionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModerationDecision
        fields = (
            "id",
            "decision_type",
            "reason_code",
            "decision_summary",
            "creator_feedback",
            "reviewer_user",
            "decided_at",
            "resource_sync_status",
        )


class FeedbackSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModerationFeedback
        fields = (
            "id",
            "feedback_type",
            "title",
            "message",
            "correction_instructions",
            "created_at",
        )


class HistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ModerationHistory
        fields = (
            "id",
            "actor_user",
            "action",
            "previous_state",
            "new_state",
            "reason_code",
            "metadata",
            "occurred_at",
        )


class AppealSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModerationAppeal
        fields = (
            "id",
            "appeal_reference",
            "status",
            "appeal_reason",
            "resolution_type",
            "resolution_reason",
            "submitted_at",
            "resolved_at",
        )


class ComplaintSerializer(serializers.ModelSerializer):
    class Meta:
        model = RightsComplaint
        fields = (
            "id",
            "complaint_reference",
            "resource_id",
            "resource_version_id",
            "rights_claim_type",
            "status",
            "received_at",
            "resolved_at",
            "resolution_code",
        )


class TakedownSerializer(serializers.ModelSerializer):
    class Meta:
        model = TakedownCase
        fields = (
            "id",
            "case_reference",
            "resource_id",
            "resource_version_id",
            "request_type",
            "urgency",
            "status",
            "restriction_status",
            "restricted_at",
            "resolved_at",
        )


class PolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = ModerationPolicyVersion
        fields = (
            "id",
            "policy_code",
            "version_number",
            "name",
            "description",
            "status",
            "effective_from",
            "effective_to",
            "approved_by",
            "approved_at",
            "created_at",
        )


class ChecklistSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReviewChecklist
        fields = (
            "id",
            "code",
            "name",
            "description",
            "version_number",
            "policy_version",
            "resource_type_code",
            "status",
            "is_required",
            "activated_at",
            "created_at",
        )


class CaseMixin:
    def case(self, pk):
        return get_object_or_404(ModerationCase, pk=pk)

    def reviewer_case(self, req, pk):
        case = self.case(pk)
        if not AssignmentService().assigned_assignment(req.user, case):
            require(req.user, "moderation.cases.read_scoped", req)
        return case


class QueueView(Base):
    serializer_class = CaseSerializer

    def get(self, req):
        require(req.user, "moderation.queue.read", req)
        from django.db import models as dj_models

        priority_rank = dj_models.Case(
            dj_models.When(priority="urgent", then=0),
            dj_models.When(priority="high", then=1),
            dj_models.When(priority="normal", then=2),
            default=3,
            output_field=dj_models.IntegerField(),
        )
        qs = (
            ModerationCase.objects.exclude(status__in=("approved", "rejected", "closed"))
            .annotate(priority_rank=priority_rank)
            .order_by("priority_rank", "submission_received_at")
        )
        status = req.GET.get("status")
        if status:
            qs = qs.filter(status=status)
        return paginate(req, qs, CaseSerializer)


class MyCasesView(Base):
    serializer_class = CaseSerializer

    def get(self, req):
        require(req.user, "moderation.queue.read", req)
        qs = (
            ModerationCase.objects.filter(assignments__reviewer_user=req.user)
            .exclude(assignments__status="released")
            .distinct()
        )
        return paginate(req, qs, CaseSerializer)


class CaseDetailView(CaseMixin, Base):
    serializer_class = CaseSerializer

    def get(self, req, pk):
        return success_response(CaseSerializer(self.reviewer_case(req, pk)).data, request=req)


class AssignView(CaseMixin, Base):
    serializer_class = AssignmentSerializer

    def post(self, req, pk):
        reviewer = get_object_or_404(User, pk=req.data.get("reviewer_user_id"))
        assignment = AssignmentService().assign(
            req.user, self.case(pk), reviewer, req.data.get("reason", ""), context=req
        )
        return success_response(AssignmentSerializer(assignment).data, status_code=201, request=req)


class AcceptAssignmentView(CaseMixin, Base):
    serializer_class = AssignmentSerializer

    def post(self, req, pk):
        return success_response(
            AssignmentSerializer(AssignmentService().accept_or_start(req.user, self.case(pk))).data,
            request=req,
        )


class ReleaseAssignmentView(CaseMixin, Base):
    serializer_class = AssignmentSerializer

    def post(self, req, pk):
        return success_response(
            AssignmentSerializer(AssignmentService().release(req.user, self.case(pk))).data,
            request=req,
        )


class StartReviewView(CaseMixin, Base):
    serializer_class = AssignmentSerializer

    def post(self, req, pk):
        return success_response(
            AssignmentSerializer(
                AssignmentService().accept_or_start(req.user, self.case(pk), start=True)
            ).data,
            request=req,
        )


class ChecklistView(CaseMixin, Base):
    serializer_class = ItemSerializer

    def get(self, req, pk):
        case = self.reviewer_case(req, pk)
        require(req.user, "moderation.checklist.read", req)
        return success_response(
            ItemSerializer(case.checklist.items.filter(status="active"), many=True).data,
            request=req,
        )


class ResponsesView(CaseMixin, Base):
    serializer_class = ResponseSerializer

    def get(self, req, pk):
        return paginate(
            req,
            self.reviewer_case(req, pk).checklist_responses.order_by("completed_at"),
            ResponseSerializer,
        )


class ResponseWriteView(CaseMixin, Base):
    serializer_class = ResponseSerializer

    def put(self, req, pk, item_id):
        case = self.reviewer_case(req, pk)
        item = get_object_or_404(ReviewChecklistItem, pk=item_id)
        response = ChecklistService().respond(
            req.user,
            case,
            item,
            req.data.get("response_value", ""),
            req.data.get("reviewer_comment", ""),
        )
        return success_response(ResponseSerializer(response).data, request=req)


class EvidenceView(CaseMixin, Base):
    serializer_class = EvidenceSerializer

    def get(self, req, pk):
        require(req.user, "moderation.evidence.read_internal", req)
        return paginate(
            req, self.reviewer_case(req, pk).evidence.order_by("-created_at"), EvidenceSerializer
        )

    def post(self, req, pk):
        require(req.user, "moderation.evidence.create", req)
        case = self.reviewer_case(req, pk)
        response = None
        if req.data.get("checklist_response_id"):
            response = get_object_or_404(
                ChecklistResponse, pk=req.data.get("checklist_response_id"), moderation_case=case
            )
        evidence = ModerationEvidence.objects.create(
            moderation_case=case,
            checklist_response=response,
            evidence_type=req.data.get("evidence_type", "reviewer_note"),
            reference_type=req.data.get("reference_type", ""),
            reference_id=req.data.get("reference_id", ""),
            description=req.data.get("description", ""),
            submitted_by_user=req.user,
            visibility=req.data.get("visibility", "internal"),
        )
        return success_response(EvidenceSerializer(evidence).data, status_code=201, request=req)


class DecisionWriteView(CaseMixin, Base):
    serializer_class = DecisionSerializer
    outcome = ""

    def post(self, req, pk):
        decision = DecisionService().decide(
            req.user,
            self.case(pk),
            self.outcome,
            req.data.get("reason_code", ""),
            req.data.get("decision_summary", ""),
            req.data.get("creator_feedback", ""),
            req.data.get("correction_instructions", ""),
            context=req,
        )
        try:
            synchronize_moderation_decision_task.delay(str(decision.id))
        except Exception:
            # The committed decision is authoritative. Broker failure must not
            # roll it back or block the reviewer response; reconciliation retries sync.
            import logging

            logging.getLogger(__name__).warning(
                "Moderation decision synchronization dispatch failed", exc_info=True
            )
        decision.refresh_from_db()
        return success_response(DecisionSerializer(decision).data, status_code=201, request=req)


class ApproveView(DecisionWriteView):
    outcome = "approve"


class RequestChangesView(DecisionWriteView):
    outcome = "request_changes"


class RejectView(DecisionWriteView):
    outcome = "reject"


class DecisionsView(CaseMixin, Base):
    serializer_class = DecisionSerializer

    def get(self, req, pk):
        return paginate(
            req, self.reviewer_case(req, pk).decisions.order_by("-decided_at"), DecisionSerializer
        )


class HistoryView(CaseMixin, Base):
    serializer_class = HistorySerializer

    def get(self, req, pk):
        require(req.user, "moderation.history.read", req)
        return paginate(
            req, self.reviewer_case(req, pk).history.order_by("-occurred_at"), HistorySerializer
        )


class CreatorCasesView(Base):
    serializer_class = CaseSerializer

    def get(self, req):
        qs = ModerationCase.objects.filter(submitted_by_user=req.user).order_by("-created_at")
        return paginate(req, qs, CaseSerializer)


class CreatorCaseDetailView(Base):
    serializer_class = CaseSerializer

    def case(self, req, reference):
        return get_object_or_404(
            ModerationCase, case_reference=reference, submitted_by_user=req.user
        )

    def get(self, req, reference):
        return success_response(CaseSerializer(self.case(req, reference)).data, request=req)


class CreatorFeedbackView(CreatorCaseDetailView):
    serializer_class = FeedbackSerializer

    def get(self, req, reference):
        qs = self.case(req, reference).feedback.filter(visibility="creator").order_by("-created_at")
        return paginate(req, qs, FeedbackSerializer)


class CreatorAppealsView(CreatorCaseDetailView):
    serializer_class = AppealSerializer

    def get(self, req, reference):
        return paginate(
            req, self.case(req, reference).appeals.order_by("-submitted_at"), AppealSerializer
        )

    def post(self, req, reference):
        case = self.case(req, reference)
        decision = get_object_or_404(
            ModerationDecision, pk=req.data.get("decision_id"), moderation_case=case
        )
        appeal = AppealService().submit(
            req.user,
            case,
            decision,
            req.data.get("appeal_reason", ""),
            req.data.get("supporting_evidence_reference", ""),
        )
        return success_response(AppealSerializer(appeal).data, status_code=201, request=req)


class AppealResolveView(Base):
    serializer_class = AppealSerializer

    def post(self, req, pk):
        appeal = get_object_or_404(ModerationAppeal, pk=pk)
        result = AppealService().resolve(
            req.user,
            appeal,
            req.data.get("resolution", ""),
            req.data.get("resolution_reason", ""),
            context=req,
        )
        return success_response(AppealSerializer(result).data, request=req)


class RightsComplaintsView(Base):
    serializer_class = ComplaintSerializer

    def post(self, req):
        complaint = RightsTakedownService().submit_complaint(
            req.user if req.user.is_authenticated else None, req.data
        )
        return success_response(ComplaintSerializer(complaint).data, status_code=201, request=req)


class AdminRightsComplaintsView(Base):
    serializer_class = ComplaintSerializer

    def get(self, req):
        require(req.user, "moderation.rights_complaint.read", req)
        return paginate(req, RightsComplaint.objects.order_by("-received_at"), ComplaintSerializer)


class AdminComplaintActionView(Base):
    serializer_class = TakedownSerializer

    def post(self, req, pk, action):
        complaint = get_object_or_404(RightsComplaint, pk=pk)
        if action == "open-takedown":
            case = RightsTakedownService().open_takedown(req.user, complaint, context=req)
            return success_response(TakedownSerializer(case).data, status_code=201, request=req)
        if action == "request-information":
            require(req.user, "moderation.rights_complaint.assign", req)
            complaint.status = "information_requested"
            complaint.save(update_fields=("status", "updated_at"))
            return success_response(ComplaintSerializer(complaint).data, request=req)
        if action == "resolve":
            require(req.user, "moderation.rights_complaint.resolve", req)
            complaint.status = "resolved"
            complaint.resolution_code = req.data.get("resolution_code", "closed")
            complaint.resolution_summary = req.data.get("resolution_summary", "")
            complaint.resolved_at = complaint.resolved_at or timezone.now()
            complaint.save()
            return success_response(ComplaintSerializer(complaint).data, request=req)
        raise serializers.ValidationError("Unsupported complaint action.")


class AdminTakedownsView(Base):
    serializer_class = TakedownSerializer

    def get(self, req):
        require(req.user, "moderation.rights_complaint.read", req)
        return paginate(req, TakedownCase.objects.order_by("-created_at"), TakedownSerializer)


class AdminTakedownActionView(Base):
    serializer_class = TakedownSerializer

    def post(self, req, pk, action):
        case = get_object_or_404(TakedownCase, pk=pk)
        if action == "restrict":
            result = RightsTakedownService().restrict(
                req.user, case, req.data.get("reason", ""), context=req
            )
        elif action == "resolve":
            result = RightsTakedownService().resolve(
                req.user, case, req.data.get("reason", ""), context=req
            )
        elif action == "restore":
            result = RightsTakedownService().restore(
                req.user, case, req.data.get("reason", ""), context=req
            )
        else:
            raise serializers.ValidationError("Unsupported takedown action.")
        return success_response(TakedownSerializer(result).data, request=req)


class AdminPoliciesView(Base):
    serializer_class = PolicySerializer

    def get(self, req):
        require(req.user, "moderation.policy.manage", req)
        return paginate(
            req,
            ModerationPolicyVersion.objects.order_by("policy_code", "-version_number"),
            PolicySerializer,
        )

    def post(self, req):
        require(req.user, "moderation.policy.manage", req)
        policy = ModerationPolicyVersion.objects.create(
            policy_code=req.data.get("policy_code", ""),
            version_number=int(req.data.get("version_number", 1)),
            name=req.data.get("name", ""),
            description=req.data.get("description", ""),
            status="draft",
            created_by=req.user,
        )
        return success_response(PolicySerializer(policy).data, status_code=201, request=req)


class AdminPolicyActivateView(Base):
    serializer_class = PolicySerializer

    def post(self, req, pk):
        policy = get_object_or_404(ModerationPolicyVersion, pk=pk)
        result = PolicyChecklistService().activate_policy(req.user, policy, context=req)
        return success_response(PolicySerializer(result).data, request=req)


class AdminChecklistsView(Base):
    serializer_class = ChecklistSerializer

    def get(self, req):
        require(req.user, "moderation.checklist.manage", req)
        return paginate(
            req, ReviewChecklist.objects.order_by("code", "-version_number"), ChecklistSerializer
        )

    def post(self, req):
        checklist = PolicyChecklistService().create_draft_checklist(req.user, req.data, context=req)
        return success_response(ChecklistSerializer(checklist).data, status_code=201, request=req)


class AdminChecklistActivateView(Base):
    serializer_class = ChecklistSerializer

    def post(self, req, pk):
        checklist = get_object_or_404(ReviewChecklist, pk=pk)
        result = PolicyChecklistService().activate_checklist(req.user, checklist, context=req)
        return success_response(ChecklistSerializer(result).data, request=req)


class AdminChecklistItemsView(Base):
    serializer_class = ItemSerializer

    def post(self, req, pk):
        checklist = get_object_or_404(ReviewChecklist, pk=pk)
        item = PolicyChecklistService().add_item(req.user, checklist, req.data, context=req)
        return success_response(ItemSerializer(item).data, status_code=201, request=req)


class ModerationReportView(Base):
    def get(self, req):
        require(req.user, "moderation.report.read", req)
        return success_response(ReportingService().overview(), request=req)


class InternalIntakeView(Base):
    permission_classes = (AllowAny,)

    def post(self, req):
        import hmac

        from django.conf import settings

        secret = getattr(
            settings,
            "MODERATION_INTERNAL_SERVICE_TOKEN",
            getattr(settings, "RESOURCE_INTERNAL_SERVICE_TOKEN", ""),
        )
        if not secret or not hmac.compare_digest(secret, req.headers.get("X-Service-Token", "")):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Service authentication failed.")
        case = IntakeService().intake_submission(req.data.get("submission_id"))
        return success_response(CaseSerializer(case).data, status_code=201, request=req)
