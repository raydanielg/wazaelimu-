# ruff: noqa
import uuid

import pytest
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone
from rest_framework.test import APIClient

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.creators.models import CreatorProfile
from apps.education_structure.bootstrap import bootstrap_education_structure
from apps.education_structure.models import EducationLevel, ResourceCategory, Subject
from apps.identity.models import AuthSession
from apps.identity.tests.conftest import auth_client_for, create_verified_user, unique_email
from apps.media_management.bootstrap import bootstrap_media_management
from apps.media_management.models import MediaAsset, MediaQuarantineRecord
from apps.moderation.bootstrap import bootstrap_moderation
from apps.moderation.models import (
    ChecklistResponse,
    ModerationAppeal,
    ModerationCase,
    ModerationDecision,
    ModerationEvidence,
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
    RightsTakedownService,
)
from apps.resources.bootstrap import bootstrap_resources
from apps.resources.models import ResourceSubmission
from apps.resources.services import ResourceService, SubmissionService


@pytest.fixture(autouse=True)
def boot(db):
    cache.clear()
    bootstrap_rbac()
    bootstrap_education_structure()
    bootstrap_resources()
    bootstrap_media_management()
    bootstrap_moderation()
    yield
    cache.clear()


def approved_creator(email=None):
    u = create_verified_user(email=email or unique_email("modcreator"))
    grant_role(u, "creator")
    p = CreatorProfile.objects.create(
        user=u,
        public_creator_name="Moderated Creator",
        verification_status="verified",
        application_status="approved",
        operational_status="active",
    )
    return u, p


def reviewer(email=None):
    u = create_verified_user(email=email or unique_email("reviewer"))
    grant_role(u, "reviewer_moderator")
    cache.clear()
    return u


def taxonomy():
    return (
        ResourceCategory.objects.create(name="Books", code="books"),
        EducationLevel.objects.create(code="primary", name="Primary"),
        Subject.objects.create(code="science", canonical_name="Science"),
    )


def resource_payload(profile, cat, lv, sub):
    return {
        "owner_type": "creator",
        "owner_id": str(profile.id),
        "resource_type_code": "ebook",
        "title": "Moderated Algebra",
        "description": "Learn algebra",
        "primary_category_id": str(cat.id),
        "education_level_id": str(lv.id),
        "primary_subject_id": str(sub.id),
        "pricing_mode": "free",
        "proposed_price_amount": 0,
    }


def ready_asset(u, p):
    return MediaAsset.objects.create(
        owner_type="creator",
        owner_reference=p.id,
        uploaded_by_user=u,
        asset_type="document",
        original_filename="lesson.pdf",
        display_filename="lesson.pdf",
        detected_mime_type="application/pdf",
        file_extension="pdf",
        file_size_bytes=1000,
        checksum_value="a" * 64,
        security_status="clean",
        processing_status="completed",
        lifecycle_status="ready",
    )


def submitted_case(run_intake=True):
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, resource_payload(p, cat, lv, sub))
    ResourceService().declare_rights(u, r, {"ownership_declaration": "I own this content"})
    asset = ready_asset(u, p)
    ResourceService().attach_media(u, r, asset.id)
    submission = SubmissionService().submit(u, r, idempotency_key=f"sub-{uuid.uuid4().hex[:8]}")
    case = IntakeService().intake_submission(submission.id) if run_intake else None
    return u, p, r, submission, asset, case


def complete_checklist(user, case):
    for item in case.checklist.items.all():
        response = ChecklistService().respond(user, case, item, "pass", "checked")
        if item.evidence_required:
            ModerationEvidence.objects.create(
                moderation_case=case,
                checklist_response=response,
                evidence_type="reviewer_observation",
                description="reviewed",
                submitted_by_user=user,
            )


def assigned_in_review(case):
    rev = reviewer()
    assignment = AssignmentService().assign(case.submitted_by_user, case, rev) if False else None
    # Directly create assignment through service using a test administrator in API-independent tests.
    admin = create_verified_user(email=unique_email("modadmin"))
    grant_role(admin, "administrator")
    # administrator requires MFA in real privileged contexts; direct service tests use reviewer assignment creation below.
    from apps.moderation.models import ReviewAssignment

    assignment = ReviewAssignment.objects.create(moderation_case=case, reviewer_user=rev)
    case.status = "in_review"
    case.save(update_fields=("status",))
    return rev, assignment


@pytest.mark.django_db
def test_bootstrap_policy_checklist_and_permissions():
    result = bootstrap_moderation()
    assert result["permissions"] == 33
    assert ReviewChecklistItem.objects.count() >= 8
    assert {i.item_code for i in ReviewChecklistItem.objects.all()} >= {
        "educational_relevance",
        "quality_completeness",
        "media_safety",
        "rights_licensing",
        "policy_compliance",
        "price_preview_description",
        "privacy_personal_data",
        "decision_evidence",
    }


@pytest.mark.django_db
def test_intake_creates_idempotent_case_and_validates_dependencies():
    u, p, r, submission, asset, case = submitted_case()
    assert case.status == "queued"
    assert case.policy_version.status == "active"
    submission.refresh_from_db()
    assert submission.moderation_case_reference == case.case_reference
    again = IntakeService().intake_submission(submission.id)
    assert again.id == case.id
    assert ModerationCase.objects.count() == 1


@pytest.mark.django_db
def test_quarantined_media_blocks_normal_review():
    u, p, r, submission, asset, case = submitted_case()
    asset.lifecycle_status = "quarantined"
    asset.security_status = "infected"
    asset.save()
    MediaQuarantineRecord.objects.create(
        media_asset=asset, reason_code="eicar", security_classification="infected"
    )
    other_sub = ResourceSubmission.objects.create(
        resource=r,
        resource_version=submission.resource_version,
        submission_reference="blocked-sub",
        submission_status="submitted",
    )
    blocked = IntakeService().intake_submission(other_sub.id)
    assert blocked.status == "validation_failed"
    assert blocked.blocking_reason == "media_not_safe_or_ready"


@pytest.mark.django_db
def test_self_review_is_rejected():
    u, p, r, submission, asset, case = submitted_case()
    with pytest.raises(PermissionDenied):
        AssignmentService().assign(u, case, u)


@pytest.mark.django_db
def test_checklist_rules_and_incomplete_decision_blocked():
    u, p, r, submission, asset, case = submitted_case()
    rev, assignment = assigned_in_review(case)
    item = case.checklist.items.get(item_code="educational_relevance")
    with pytest.raises(ValidationError):
        ChecklistService().respond(rev, case, item, "fail", "")
    with pytest.raises(ValidationError):
        ChecklistService().respond(rev, case, item, "na", "not applicable")
    ChecklistService().respond(rev, case, item, "pass", "relevant")
    with pytest.raises(ValidationError):
        DecisionService().decide(rev, case, "approve", "ok")


@pytest.mark.django_db
def test_request_changes_requires_feedback_and_synchronizes_resource():
    u, p, r, submission, asset, case = submitted_case()
    rev, assignment = assigned_in_review(case)
    complete_checklist(rev, case)
    with pytest.raises(ValidationError):
        DecisionService().decide(rev, case, "request_changes", "needs_work")
    decision = DecisionService().decide(
        rev,
        case,
        "request_changes",
        "metadata_quality",
        feedback="Correct the description.",
        corrections="Align subject and description.",
    )
    assert decision.decision_type == "request_changes"
    assert case.feedback.filter(
        visibility="creator", correction_instructions__contains="Align"
    ).exists()
    DecisionService().synchronize_resource(decision)
    submission.refresh_from_db()
    r.refresh_from_db()
    submission.resource_version.refresh_from_db()
    assert submission.submission_status == "changes_requested"
    assert r.lifecycle_status == "changes_requested"
    assert submission.resource_version.version_status == "changes_requested"
    assert decision.resource_sync_status == "synchronized"


@pytest.mark.django_db
def test_approve_requires_completed_checklist_and_is_idempotent_guarded():
    u, p, r, submission, asset, case = submitted_case()
    rev, assignment = assigned_in_review(case)
    complete_checklist(rev, case)
    decision = DecisionService().decide(
        rev, case, "approve", "approved_quality", feedback="Approved."
    )
    DecisionService().synchronize_resource(decision)
    submission.refresh_from_db()
    r.refresh_from_db()
    assert submission.submission_status == "approved"
    assert r.lifecycle_status == "approved"
    with pytest.raises(ValidationError):
        DecisionService().decide(rev, case, "approve", "duplicate")


@pytest.mark.django_db
def test_unassigned_or_creator_cannot_decide():
    u, p, r, submission, asset, case = submitted_case()
    rev = reviewer()
    with pytest.raises(PermissionDenied):
        DecisionService().decide(rev, case, "reject", "policy", feedback="Rejected")
    rev, assignment = assigned_in_review(case)
    complete_checklist(rev, case)
    decision = DecisionService().decide(
        rev, case, "reject", "policy_violation", feedback="Rejected for policy reasons."
    )
    assert decision.decision_type == "reject"


@pytest.mark.django_db
def test_creator_feedback_api_and_cross_creator_idor_blocked():
    u, p, r, submission, asset, case = submitted_case()
    rev, assignment = assigned_in_review(case)
    complete_checklist(rev, case)
    DecisionService().decide(
        rev,
        case,
        "request_changes",
        "metadata",
        feedback="Fix metadata",
        corrections="Correct fields",
    )
    c = APIClient()
    c.force_authenticate(u)
    response = c.get(f"/api/v1/creator/moderation/{case.case_reference}/feedback/")
    assert response.status_code == 200
    other = create_verified_user(email=unique_email("intruder"))
    c2 = APIClient()
    c2.force_authenticate(other)
    assert c2.get(f"/api/v1/creator/moderation/{case.case_reference}/feedback/").status_code == 404


@pytest.mark.django_db
def test_appeal_submission_and_original_reviewer_independence():
    u, p, r, submission, asset, case = submitted_case()
    rev, assignment = assigned_in_review(case)
    complete_checklist(rev, case)
    decision = DecisionService().decide(
        rev, case, "reject", "rights_unclear", feedback="Rights evidence insufficient."
    )
    appeal = AppealService().submit(u, case, decision, "I have additional rights evidence")
    assert appeal.status == "submitted"
    with pytest.raises(PermissionDenied):
        AppealService().resolve(rev, appeal, "upheld", "original stands")
    second = reviewer()
    AppealService().resolve(second, appeal, "upheld", "original stands")
    appeal.refresh_from_db()
    assert appeal.status == "upheld"
    assert ModerationDecision.objects.filter(id=decision.id).exists()


@pytest.mark.django_db
def test_rights_complaint_and_takedown_restrict_are_authorized():
    u, p, r, submission, asset, case = submitted_case()
    complainant = create_verified_user(email=unique_email("complainant"))
    service = RightsTakedownService()
    complaint = service.submit_complaint(
        complainant,
        {
            "resource_id": str(r.id),
            "complainant_name": "Rights Holder",
            "contact_reference": "rights@example.com",
            "complaint_summary": "This reproduces my work.",
            "work_identification": "Original algebra workbook",
        },
    )
    assert complaint.status == "received"
    unauthorized = reviewer()
    with pytest.raises(PermissionDenied):
        service.open_takedown(unauthorized, complaint)
    admin = create_verified_user(email=unique_email("rightsadmin"))
    grant_role(admin, "administrator")
    # Direct service call without MFA-backed request intentionally fails closed for privileged admin roles.
    with pytest.raises(PermissionDenied):
        service.open_takedown(admin, complaint)


@pytest.mark.django_db
def test_internal_intake_requires_service_token(settings):
    u, p, r, submission, asset, case = submitted_case()
    ModerationCase.objects.all().delete()
    settings.MODERATION_INTERNAL_SERVICE_TOKEN = "svc"
    c = APIClient()
    assert c.post(
        "/api/v1/moderation/internal/intake/", {"submission_id": str(submission.id)}, format="json"
    ).status_code in (401, 403)
    response = c.post(
        "/api/v1/moderation/internal/intake/",
        {"submission_id": str(submission.id)},
        format="json",
        HTTP_X_SERVICE_TOKEN="svc",
    )
    assert response.status_code == 201
    assert ModerationCase.objects.filter(
        resource_submission_reference=submission.submission_reference
    ).exists()


@pytest.mark.django_db
def test_admin_assignment_api_requires_mfa_security_context():
    u, p, r, submission, asset, case = submitted_case()
    admin = create_verified_user(email=unique_email("assignadmin"))
    grant_role(admin, "administrator")
    rev = reviewer()
    client, _ = auth_client_for(admin)
    session = AuthSession.objects.filter(user=admin).order_by("-created_at").first()
    session.mfa_verified_at = timezone.now()
    session.save(update_fields=("mfa_verified_at",))
    cache.clear()
    response = client.post(
        f"/api/v1/moderation/cases/{case.id}/assign/",
        {"reviewer_user_id": str(rev.id)},
        format="json",
    )
    assert response.status_code == 201, response.content
    assert response.json()["data"]["reviewer_user"] == str(rev.id)


@pytest.mark.django_db
def test_media_validation_pending_can_recover_to_queue():
    u, p, r, submission, asset, _ = submitted_case(run_intake=False)
    asset.lifecycle_status = "processing"
    asset.security_status = "scanning"
    asset.processing_status = "processing"
    asset.save()
    pending = IntakeService().intake_submission(submission.id)
    assert pending.status == "validation_pending"
    assert pending.blocking_reason == "media_security_or_processing_pending"
    asset.lifecycle_status = "ready"
    asset.security_status = "clean"
    asset.processing_status = "completed"
    asset.save()
    recovered = IntakeService().intake_submission(submission.id)
    assert recovered.id == pending.id
    assert recovered.status == "queued"
    assert ModerationCase.objects.count() == 1


@pytest.mark.django_db
def test_inactive_taxonomy_blocks_intake():
    u, p, r, submission, asset, _ = submitted_case(run_intake=False)
    ResourceCategory.objects.filter(id=r.primary_category_id).update(status="archived")
    case = IntakeService().intake_submission(submission.id)
    assert case.status == "validation_failed"
    assert case.blocking_reason == "taxonomy_reference_invalid_or_inactive"


@pytest.mark.django_db
def test_unauthenticated_creator_moderation_api_is_denied():
    response = APIClient().get("/api/v1/creator/moderation/")
    assert response.status_code in (401, 403)


@pytest.mark.django_db
def test_takedown_restrict_and_restore_use_resource_lifecycle_service():
    u, p, r, submission, asset, case = submitted_case()
    rev, assignment = assigned_in_review(case)
    complete_checklist(rev, case)
    decision = DecisionService().decide(
        rev, case, "approve", "approved_quality", feedback="Approved."
    )
    DecisionService().synchronize_resource(decision)
    r.refresh_from_db()
    assert r.lifecycle_status == "approved"
    complainant = create_verified_user(email=unique_email("rightsowner"))
    complaint = RightsTakedownService().submit_complaint(
        complainant,
        {
            "resource_id": str(r.id),
            "complainant_name": "Rights Holder",
            "contact_reference": "rights@example.com",
            "complaint_summary": "Unauthorized reproduction.",
            "work_identification": "Original workbook",
        },
    )
    admin = create_verified_user(email=unique_email("takedownadmin"))
    grant_role(admin, "administrator")
    from types import SimpleNamespace

    now = timezone.now()
    ctx = SimpleNamespace(auth_session=SimpleNamespace(mfa_verified_at=now, created_at=now))
    service = RightsTakedownService()
    takedown = service.open_takedown(admin, complaint, context=ctx)
    restricted = service.restrict(admin, takedown, "temporary rights investigation", context=ctx)
    r.refresh_from_db()
    assert restricted.status == "restricted"
    assert restricted.prior_lifecycle_status == "approved"
    assert r.lifecycle_status == "suspended"
    assert r.visibility_status == "restricted"
    restored = service.restore(
        admin, restricted, "complaint resolved without infringement finding", context=ctx
    )
    r.refresh_from_db()
    assert restored.restriction_status == "restored"
    assert r.lifecycle_status == "approved"
    assert r.visibility_status == "private"


@pytest.mark.django_db
def test_reporting_endpoint_requires_admin_permission():
    u, p, r, submission, asset, case = submitted_case()
    rev = reviewer()
    c = APIClient()
    c.force_authenticate(rev)
    denied = c.get("/api/v1/admin/moderation/reports/overview/")
    assert denied.status_code == 403
    admin = create_verified_user(email=unique_email("reportadmin"))
    grant_role(admin, "administrator")
    client, _ = auth_client_for(admin)
    session = AuthSession.objects.filter(user=admin).order_by("-created_at").first()
    session.mfa_verified_at = timezone.now()
    session.save(update_fields=("mfa_verified_at",))
    cache.clear()
    response = client.get("/api/v1/admin/moderation/reports/overview/")
    assert response.status_code == 200, response.content
    assert response.json()["data"]["total_cases"] == 1


@pytest.mark.django_db
def test_decision_api_survives_broker_dispatch_failure(monkeypatch):
    u, p, r, submission, asset, case = submitted_case()
    rev, assignment = assigned_in_review(case)
    complete_checklist(rev, case)

    def broken_delay(*args, **kwargs):
        raise ConnectionError("broker unavailable")

    monkeypatch.setattr(
        "apps.moderation.api.views.synchronize_moderation_decision_task.delay", broken_delay
    )
    c = APIClient()
    c.force_authenticate(rev)
    response = c.post(
        f"/api/v1/moderation/cases/{case.id}/approve/",
        {"reason_code": "approved_quality", "creator_feedback": "Approved."},
        format="json",
    )
    assert response.status_code == 201, response.content
    case.refresh_from_db()
    assert case.status == "approved"
    assert ModerationDecision.objects.filter(moderation_case=case).count() == 1


@pytest.mark.django_db
def test_policy_checklist_versioning_and_active_immutability():
    from types import SimpleNamespace
    from apps.moderation.models import ModerationPolicyVersion, ReviewChecklist
    from apps.moderation.services import PolicyChecklistService

    admin = create_verified_user(email=unique_email("policyadmin"))
    grant_role(admin, "administrator")
    now = timezone.now()
    ctx = SimpleNamespace(auth_session=SimpleNamespace(mfa_verified_at=now, created_at=now))
    service = PolicyChecklistService()
    active_policy = ModerationPolicyVersion.objects.get(status="active")
    draft_policy = ModerationPolicyVersion.objects.create(
        policy_code=active_policy.policy_code, version_number=2, name="Draft v2", status="draft"
    )
    service.activate_policy(admin, draft_policy, context=ctx)
    active_policy.refresh_from_db()
    draft_policy.refresh_from_db()
    assert active_policy.status == "superseded"
    assert draft_policy.status == "active"
    active_checklist = ReviewChecklist.objects.get(
        code="baseline_resource_review", version_number=1
    )
    with pytest.raises(ValidationError):
        service.add_item(admin, active_checklist, {"item_code": "new", "title": "New"}, context=ctx)
    draft = service.create_draft_checklist(
        admin,
        {
            "code": "baseline_resource_review",
            "version_number": 2,
            "name": "Baseline v2",
            "policy_version_id": str(draft_policy.id),
        },
        context=ctx,
    )
    service.add_item(
        admin,
        draft,
        {"item_code": "educational_relevance", "title": "Educational relevance"},
        context=ctx,
    )
    service.activate_checklist(admin, draft, context=ctx)
    active_checklist.refresh_from_db()
    draft.refresh_from_db()
    assert active_checklist.status == "superseded"
    assert draft.status == "active"


@pytest.mark.django_db
def test_duplicate_active_rights_complaint_and_invalid_version_rejected():
    u, p, r, submission, asset, case = submitted_case()
    complainant = create_verified_user(email=unique_email("dupcomplainant"))
    service = RightsTakedownService()
    data = {
        "resource_id": str(r.id),
        "complainant_name": "Rights Holder",
        "contact_reference": "same@example.com",
        "complaint_summary": "Unauthorized reproduction.",
        "work_identification": "Original workbook",
    }
    service.submit_complaint(complainant, data)
    with pytest.raises(ValidationError):
        service.submit_complaint(complainant, data)
    bad = dict(data)
    bad["contact_reference"] = "other@example.com"
    bad["resource_version_id"] = str(uuid.uuid4())
    with pytest.raises(ValidationError):
        service.submit_complaint(complainant, bad)


@pytest.mark.django_db
def test_decision_core_fields_are_immutable_after_creation():
    u, p, r, submission, asset, case = submitted_case()
    rev, assignment = assigned_in_review(case)
    complete_checklist(rev, case)
    decision = DecisionService().decide(
        rev, case, "approve", "approved_quality", feedback="Approved."
    )
    decision.reason_code = "tampered"
    with pytest.raises(ValidationError):
        decision.save()
    decision.refresh_from_db()
    assert decision.reason_code == "approved_quality"
