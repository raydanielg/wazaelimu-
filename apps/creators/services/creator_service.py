from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.access_control.models import Role, UserRoleAssignment
from apps.access_control.services.authorization_service import AuthorizationService
from apps.access_control.services.role_assignment_service import RoleAssignmentService
from apps.creators.exceptions import (
    CreatorConflictError,
    CreatorNotFound,
    CreatorPermissionDenied,
    CreatorValidationError,
)
from apps.creators.models import (
    CreatorApplication,
    CreatorProfile,
    CreatorStatusHistory,
    CreatorVerificationCase,
    CreatorVerificationEvidence,
    application_reference,
)
from apps.creators.services.agreement_service import CreatorAgreementService
from apps.creators.services.audit_service import record_event
from apps.creators.services.eligibility_service import EligibilityService
from apps.creators.services.media_service import (
    PrivateMediaAdapter,
    validate_controlled_evidence_reference,
)

DRAFT_EDITABLE = {"creator_type", "proposed_public_name", "professional_title", "biography", "expertise_summary", "website_url", "application_data"}
PROFILE_EDITABLE = {"public_creator_name", "professional_title", "professional_biography", "expertise_summary", "professional_website_url", "public_slug", "public_profile_status"}


def validated_save(obj):
    try:
        if hasattr(obj, "application_reference") and not obj.application_reference:
            obj.application_reference = application_reference("CRA")
        obj.full_clean()
        obj.save()
        return obj
    except DjangoValidationError as exc:
        raise CreatorValidationError("One or more fields are invalid.", ) from exc


def snapshot(application):
    return {
        "creator_type": application.creator_type,
        "proposed_public_name": application.proposed_public_name,
        "professional_title": application.professional_title,
        "biography": application.biography,
        "expertise_summary": application.expertise_summary,
        "website_url": application.website_url,
        "application_data": application.application_data,
    }


class CreatorOnboardingService:
    def __init__(self):
        self.eligibility = EligibilityService()

    def profile_for_user(self, user):
        try:
            return CreatorProfile.objects.select_related("user").get(user=user)
        except CreatorProfile.DoesNotExist as exc:
            raise CreatorNotFound("Creator profile not found.") from exc

    def create_application(self, user, data):
        creator_type = data.get("creator_type", "independent_creator")
        self.eligibility.validate_user(user, "creators.eligibility", creator_type)
        unknown = set(data) - DRAFT_EDITABLE
        if unknown:
            raise CreatorValidationError(f"Unsupported application fields: {', '.join(sorted(unknown))}")
        if CreatorApplication.objects.filter(
            applicant_user=user,
            status__in=("draft", "submitted", "pending_review", "in_review", "changes_requested"),
        ).exists():
            raise CreatorConflictError("An active creator application already exists.")
        try:
            with transaction.atomic():
                profile, _ = CreatorProfile.objects.get_or_create(
                    user=user,
                    defaults={
                        "public_creator_name": data.get("proposed_public_name") or user.display_name or user.username,
                        "creator_type": creator_type,
                        "operational_status": "onboarding",
                    },
                )
                if profile.operational_status in {"suspended", "deactivated", "closed"}:
                    raise CreatorConflictError("This creator identity cannot start a new application in its current state.")
                application = CreatorApplication(
                    applicant_user=user, creator_profile=profile, creator_type=creator_type,
                    proposed_public_name=data.get("proposed_public_name", profile.public_creator_name),
                    professional_title=data.get("professional_title", ""),
                    biography=data.get("biography", ""), expertise_summary=data.get("expertise_summary", ""),
                    website_url=data.get("website_url", ""), application_data=data.get("application_data", {}),
                )
                validated_save(application)
                profile.application_status = "draft"
                profile.save(update_fields=("application_status", "updated_at"))
                record_event("creator.application_created", user, user, application, new_status="draft")
                return application
        except IntegrityError as exc:
            raise CreatorConflictError("An active creator application already exists.") from exc

    def update_draft(self, user, application, data):
        if application.applicant_user_id != user.id:
            raise CreatorPermissionDenied("You can only modify your own application.")
        if application.status not in {"draft", "changes_requested"}:
            raise CreatorConflictError("Only draft or change-requested applications can be edited.")
        unknown = set(data) - DRAFT_EDITABLE
        if unknown:
            raise CreatorValidationError(f"Unsupported application fields: {', '.join(sorted(unknown))}")
        with transaction.atomic():
            application = CreatorApplication.objects.select_for_update().get(pk=application.pk)
            for field, value in data.items():
                setattr(application, field, value)
            application.version = getattr(application, "version", 1)
            validated_save(application)
            record_event("creator.application_updated", user, user, application, previous_status=application.status, new_status=application.status, metadata={"fields": sorted(data)})
            return application

    def submit(self, user, application):
        if application.applicant_user_id != user.id:
            raise CreatorPermissionDenied("You can only submit your own application.")
        self.eligibility.validate_user(user, "creators.eligibility", application.creator_type)
        with transaction.atomic():
            application = CreatorApplication.objects.select_for_update().get(pk=application.pk)
            if application.status not in {"draft", "changes_requested"}:
                raise CreatorConflictError("This application cannot be submitted from its current state.")
            required = ("proposed_public_name", "creator_type")
            if any(not getattr(application, field, None) for field in required):
                raise CreatorValidationError("Required application fields are incomplete.")
            previous = application.status
            application.status = "pending_review"
            application.submitted_at = timezone.now()
            application.application_version += 1 if previous == "changes_requested" else 0
            application.submitted_snapshot = snapshot(application)
            application.save(update_fields=("status", "submitted_at", "application_version", "submitted_snapshot", "updated_at"))
            profile = application.creator_profile
            profile.application_status = "pending_review"
            profile.public_creator_name = application.proposed_public_name
            profile.professional_title = application.professional_title
            profile.professional_biography = application.biography
            profile.expertise_summary = application.expertise_summary
            profile.professional_website_url = application.website_url
            profile.creator_type = application.creator_type
            profile.save()
            CreatorVerificationCase.objects.get_or_create(
                creator_profile=profile, application=application,
                defaults={"verification_type": "identity", "status": "pending", "submitted_at": timezone.now()},
            )
            profile.verification_status = "pending"
            profile.save(update_fields=("verification_status", "updated_at"))
            record_event("creator.application_submitted", user, user, application, previous_status=previous, new_status="pending_review")
            return application

    def withdraw(self, user, application):
        if application.applicant_user_id != user.id:
            raise CreatorPermissionDenied("You can only withdraw your own application.")
        with transaction.atomic():
            application = CreatorApplication.objects.select_for_update().get(pk=application.pk)
            if application.status not in {"draft", "submitted", "pending_review", "in_review", "changes_requested"}:
                raise CreatorConflictError("This application can no longer be withdrawn.")
            previous = application.status
            application.status = "withdrawn"
            application.save(update_fields=("status", "updated_at"))
            application.creator_profile.application_status = "withdrawn"
            application.creator_profile.save(update_fields=("application_status", "updated_at"))
            record_event("creator.application_withdrawn", user, user, application, previous_status=previous, new_status="withdrawn")
            return application

    def update_profile(self, user, profile, data):
        if profile.user_id != user.id:
            raise CreatorPermissionDenied("You can only update your own creator profile.")
        unknown = set(data) - PROFILE_EDITABLE
        if unknown:
            raise CreatorValidationError(f"Unsupported profile fields: {', '.join(sorted(unknown))}")
        forbidden = {"verification_status", "application_status", "operational_status", "approved_by", "payout_profile_reference"} & set(data)
        if forbidden:
            raise CreatorPermissionDenied("Protected business or financial fields cannot be updated here.")
        if "public_profile_status" in data:
            if data["public_profile_status"] not in {"hidden", "limited", "public"}:
                raise CreatorValidationError("Invalid public profile status.")
            if data["public_profile_status"] != "hidden" and not (
                profile.operational_status == "active" and profile.application_status == "approved" and profile.verification_status == "verified"
            ):
                raise CreatorPermissionDenied("Only approved active verified creators can enable public visibility.")
        for field, value in data.items():
            setattr(profile, field, value)
        validated_save(profile)
        record_event("creator.profile_updated", user, user, profile, metadata={"fields": sorted(data)})
        return profile


class CreatorVerificationService:
    def __init__(self, media_adapter=None):
        self.media_adapter = media_adapter or PrivateMediaAdapter()

    def submit_evidence(self, user, case, data):
        application = case.application
        if not application or application.applicant_user_id != user.id:
            raise CreatorPermissionDenied("You can only submit evidence for your own verification case.")
        if case.status in {"verified", "rejected", "revoked"}:
            raise CreatorConflictError("Evidence cannot be added to a closed verification case.")
        media_reference = data.get("media_asset_reference")
        reference = validate_controlled_evidence_reference(data.get("evidence_reference", ""))
        if media_reference:
            self.media_adapter.validate_evidence_reference(user, media_reference, data.get("evidence_type"))
        evidence = CreatorVerificationEvidence(
            verification_case=case, evidence_type=data.get("evidence_type", "identity"),
            media_asset_reference=media_reference or None, evidence_reference=reference,
            issuing_authority_reference=data.get("issuing_authority_reference", "")[:180],
            expiry_date=data.get("expiry_date"), safe_metadata={},
        )
        validated_save(evidence)
        if case.status in {"pending", "changes_requested"}:
            case.status = "in_review" if case.assigned_reviewer_id else "pending"
            case.submitted_at = timezone.now()
            case.save(update_fields=("status", "submitted_at", "updated_at"))
        record_event("creator.verification_evidence_submitted", user, user, case, metadata={"evidence_type": evidence.evidence_type})
        return evidence

    def required_configuration(self):
        config = EligibilityService().policy("creators.verification_requirements")
        required = config.get("required_evidence_types", [])
        if config.get("verification_required", True) and not required:
            raise CreatorValidationError("Creator verification requirements are not configured by the product owner.")
        return set(required)

    def review_evidence(self, reviewer, evidence, approve, reason_code="", context=None):
        application = evidence.verification_case.application
        if application and application.applicant_user_id == reviewer.id:
            raise CreatorPermissionDenied("Applicants cannot review their own evidence.")
        permission = "creators.verification.approve" if approve else "creators.verification.reject"
        if not AuthorizationService().has_permission(reviewer, permission, context):
            raise CreatorPermissionDenied("Reviewer permission is required.")
        with transaction.atomic():
            evidence = CreatorVerificationEvidence.objects.select_for_update().get(pk=evidence.pk)
            evidence.verification_status = "verified" if approve else "rejected"
            evidence.reviewed_at = timezone.now()
            evidence.reviewed_by = reviewer
            evidence.rejection_reason_code = "" if approve else reason_code
            evidence.save(update_fields=("verification_status", "reviewed_at", "reviewed_by", "rejection_reason_code", "updated_at"))
            record_event("creator.evidence_approved" if approve else "creator.evidence_rejected", reviewer, application.applicant_user if application else None, evidence.verification_case, reason_code=reason_code)
            return evidence

    def decide_case(self, reviewer, case, approve, reason_code="", context=None):
        application = case.application
        if application and application.applicant_user_id == reviewer.id:
            raise CreatorPermissionDenied("Applicants cannot decide their own verification.")
        permission = "creators.verification.approve" if approve else "creators.verification.reject"
        if not AuthorizationService().has_permission(reviewer, permission, context):
            raise CreatorPermissionDenied("Reviewer permission is required.")
        with transaction.atomic():
            case = CreatorVerificationCase.objects.select_for_update(of=("self",)).select_related("creator_profile", "application").get(pk=case.pk)
            if approve:
                required = self.required_configuration()
                approved_types = set(case.evidence.filter(verification_status="verified").values_list("evidence_type", flat=True))
                if not required.issubset(approved_types):
                    raise CreatorValidationError("Required verified evidence is incomplete.")
                case.status = "verified"
            else:
                if not reason_code:
                    raise CreatorValidationError("A rejection reason code is required.")
                case.status = "rejected"
            case.completed_at = timezone.now()
            case.reviewed_by = reviewer
            case.decision_reason_code = reason_code
            case.save(update_fields=("status", "completed_at", "reviewed_by", "decision_reason_code", "updated_at"))
            case.creator_profile.verification_status = case.status
            case.creator_profile.save(update_fields=("verification_status", "updated_at"))
            record_event("creator.verified" if approve else "creator.verification_rejected", reviewer, application.applicant_user if application else None, case, new_status=case.status, reason_code=reason_code)
            return case


class CreatorReviewService:
    def assert_reviewer(self, reviewer, permission, context=None):
        if not AuthorizationService().has_permission(reviewer, permission, context):
            raise CreatorPermissionDenied("Creator review permission is required.")

    def assign_reviewer(self, actor, application, reviewer, context=None):
        self.assert_reviewer(actor, "creators.verification.review", context)
        if reviewer.id == application.applicant_user_id:
            raise CreatorValidationError("An applicant cannot review their own application.")
        if not AuthorizationService().has_permission(reviewer, "creators.verification.review", context):
            raise CreatorValidationError("The selected reviewer does not hold creator review permission.")
        application.assigned_reviewer = reviewer
        if application.status == "pending_review":
            application.status = "in_review"
        application.save(update_fields=("assigned_reviewer", "status", "updated_at"))
        for case in application.verification_cases.all():
            case.assigned_reviewer = reviewer
            case.started_at = case.started_at or timezone.now()
            if case.status == "pending":
                case.status = "in_review"
            case.save(update_fields=("assigned_reviewer", "started_at", "status", "updated_at"))
        record_event("creator.reviewer_assigned", actor, application.applicant_user, application, new_status=application.status)
        return application

    def request_changes(self, reviewer, application, notes, reason_code="changes_required", context=None):
        self.assert_reviewer(reviewer, "creators.verification.review", context)
        if reviewer.id == application.applicant_user_id:
            raise CreatorPermissionDenied("Applicants cannot request changes on their own application.")
        if application.status not in {"pending_review", "in_review"}:
            raise CreatorConflictError("Changes can only be requested while the application is under review.")
        previous = application.status
        application.status = "changes_requested"
        application.decision_notes = notes[:2000]
        application.decision_reason_code = reason_code
        application.decision_by = reviewer
        application.decision_at = timezone.now()
        application.save(update_fields=("status", "decision_notes", "decision_reason_code", "decision_by", "decision_at", "updated_at"))
        application.creator_profile.application_status = "changes_requested"
        application.creator_profile.save(update_fields=("application_status", "updated_at"))
        record_event("creator.changes_requested", reviewer, application.applicant_user, application, previous_status=previous, new_status="changes_requested", reason_code=reason_code, reason=notes)
        return application

    def _activation_requirements(self, application):
        profile = application.creator_profile
        user = application.applicant_user
        if not user.is_active or user.account_status != "active":
            raise CreatorValidationError("The applicant account is not active.")
        if profile.operational_status in {"suspended", "deactivated", "closed"}:
            raise CreatorConflictError("The creator operational state blocks activation.")
        case = application.verification_cases.order_by("-created_at").first()
        if not case or case.status != "verified":
            raise CreatorValidationError("Required creator verification is incomplete.")
        ok, missing = CreatorAgreementService().creator_requirements_met(profile)
        if not ok:
            raise CreatorValidationError("Required creator agreements have not been accepted.")
        return profile

    def approve(self, reviewer, application, reason_code="approved", notes="", context=None):
        self.assert_reviewer(reviewer, "creators.verification.approve", context)
        if reviewer.id == application.applicant_user_id:
            raise CreatorPermissionDenied("Applicants cannot approve their own application.")
        try:
            with transaction.atomic():
                application = CreatorApplication.objects.select_for_update(of=("self",)).select_related("creator_profile", "applicant_user").get(pk=application.pk)
                if application.status not in {"pending_review", "in_review"}:
                    raise CreatorConflictError("This application is not awaiting an approval decision.")
                profile = self._activation_requirements(application)
                role = Role.objects.select_for_update().get(code="creator", is_active=True, is_assignable=True)
                assignment = RoleAssignmentService().assign_role_as_system(
                    application.applicant_user, role, scope_type="global", reason=f"creator application {application.application_reference}", system_source="module05.creator_activation"
                )
                if assignment.status != "active":
                    raise CreatorConflictError("Creator role assignment did not activate.")
                previous = application.status
                now = timezone.now()
                application.status = "approved"
                application.decision_by = reviewer
                application.decision_at = now
                application.decision_reason_code = reason_code
                application.decision_notes = notes[:2000]
                application.save(update_fields=("status", "decision_by", "decision_at", "decision_reason_code", "decision_notes", "updated_at"))
                profile.application_status = "approved"
                profile.operational_status = "active"
                profile.approved_at = now
                profile.approved_by = reviewer
                profile.public_profile_status = "limited" if profile.public_profile_status == "hidden" else profile.public_profile_status
                profile.save(update_fields=("application_status", "operational_status", "approved_at", "approved_by", "public_profile_status", "updated_at"))
                CreatorStatusHistory.objects.create(creator_profile=profile, actor=reviewer, previous_status="onboarding", new_status="active", reason_code=reason_code, reason=notes[:1000])
                record_event("creator.approved", reviewer, application.applicant_user, application, previous_status=previous, new_status="approved", reason_code=reason_code, metadata={"role_assignment": str(assignment.id)})
                return application
        except IntegrityError as exc:
            raise CreatorConflictError("A conflicting approval or role assignment already exists.") from exc

    def reject(self, reviewer, application, reason_code, notes="", context=None):
        self.assert_reviewer(reviewer, "creators.verification.reject", context)
        if reviewer.id == application.applicant_user_id:
            raise CreatorPermissionDenied("Applicants cannot reject their own application.")
        if not reason_code:
            raise CreatorValidationError("A rejection reason code is required.")
        with transaction.atomic():
            application = CreatorApplication.objects.select_for_update().get(pk=application.pk)
            if application.status not in {"pending_review", "in_review"}:
                raise CreatorConflictError("This application is not awaiting a rejection decision.")
            previous = application.status
            application.status = "rejected"
            application.decision_by = reviewer
            application.decision_at = timezone.now()
            application.decision_reason_code = reason_code
            application.decision_notes = notes[:2000]
            application.save(update_fields=("status", "decision_by", "decision_at", "decision_reason_code", "decision_notes", "updated_at"))
            application.creator_profile.application_status = "rejected"
            application.creator_profile.save(update_fields=("application_status", "updated_at"))
            record_event("creator.rejected", reviewer, application.applicant_user, application, previous_status=previous, new_status="rejected", reason_code=reason_code, reason=notes)
            return application


class CreatorStatusService:
    def suspend(self, actor, profile, reason_code, reason="", context=None):
        if not AuthorizationService().has_permission(actor, "creators.profile.suspend", context):
            raise CreatorPermissionDenied("Creator suspension permission is required.")
        if actor.id == profile.user_id:
            raise CreatorPermissionDenied("Creators cannot suspend themselves.")
        with transaction.atomic():
            profile = CreatorProfile.objects.select_for_update().get(pk=profile.pk)
            if profile.operational_status == "suspended":
                return profile
            previous = profile.operational_status
            profile.operational_status = "suspended"
            profile.suspended_at = timezone.now()
            profile.suspended_by = actor
            profile.suspension_reason_code = reason_code
            profile.public_profile_status = "hidden"
            profile.save()
            role = Role.objects.filter(code="creator").first()
            if role:
                for assignment in UserRoleAssignment.objects.filter(user=profile.user, role=role, scope_type="global", status="active"):
                    RoleAssignmentService().revoke_assignment_as_system(assignment, reason=f"creator suspension {reason_code}", system_source="module05.creator_suspension")
            CreatorStatusHistory.objects.create(creator_profile=profile, actor=actor, previous_status=previous, new_status="suspended", reason_code=reason_code, reason=reason[:1000])
            record_event("creator.suspended", actor, profile.user, profile, previous_status=previous, new_status="suspended", reason_code=reason_code)
            return profile

    def restore(self, actor, profile, reason="", context=None):
        if not AuthorizationService().has_permission(actor, "creators.profile.restore", context):
            raise CreatorPermissionDenied("Creator restoration permission is required.")
        with transaction.atomic():
            profile = CreatorProfile.objects.select_for_update().get(pk=profile.pk)
            if profile.operational_status != "suspended":
                raise CreatorConflictError("Only suspended creators can be restored.")
            if profile.application_status != "approved":
                raise CreatorConflictError("Only approved creators can be restored to active status.")
            role = Role.objects.get(code="creator")
            assignment = RoleAssignmentService().assign_role_as_system(profile.user, role, scope_type="global", reason="creator restoration", system_source="module05.creator_restore")
            if assignment.status != "active":
                raise CreatorConflictError("Creator role restoration failed.")
            previous = profile.operational_status
            profile.operational_status = "active"
            profile.suspension_reason_code = ""
            profile.save(update_fields=("operational_status", "suspension_reason_code", "updated_at"))
            CreatorStatusHistory.objects.create(creator_profile=profile, actor=actor, previous_status=previous, new_status="active", reason=reason[:1000])
            record_event("creator.restored", actor, profile.user, profile, previous_status=previous, new_status="active")
            return profile
