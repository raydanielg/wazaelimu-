from datetime import timedelta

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
    CreatorOnboardingEvent,
    PublisherApplication,
    PublisherMembership,
    PublisherProfile,
    PublisherStatusHistory,
    PublisherVerificationCase,
    PublisherVerificationEvidence,
    application_reference,
)
from apps.creators.services.agreement_service import PublisherAgreementService
from apps.creators.services.audit_service import record_event
from apps.creators.services.eligibility_service import EligibilityService
from apps.creators.services.media_service import (
    PrivateMediaAdapter,
    validate_controlled_evidence_reference,
)

PUBLISHER_APPLICATION_EDITABLE = {
    "proposed_publisher_name", "proposed_legal_business_name", "publisher_type", "business_description",
    "country_code", "website_url", "application_data",
}
PUBLISHER_PROFILE_EDITABLE = {
    "public_publisher_name", "description", "official_website_url", "public_contact_email",
    "public_contact_phone", "public_slug", "public_profile_status",
}
ROLE_BY_MEMBERSHIP = {
    "owner": "publisher_owner", "manager": "publisher_manager", "editor": "publisher_contributor",
    "contributor": "publisher_contributor", "authorized_representative": "publisher_contributor",
}


def validated_save(obj):
    try:
        if hasattr(obj, "application_reference") and not obj.application_reference:
            obj.application_reference = application_reference("PBA")
        obj.full_clean()
        obj.save()
        return obj
    except DjangoValidationError as exc:
        raise CreatorValidationError("One or more publisher fields are invalid.") from exc


def application_snapshot(application):
    return {
        "proposed_publisher_name": application.proposed_publisher_name,
        "proposed_legal_business_name": application.proposed_legal_business_name,
        "publisher_type": application.publisher_type,
        "business_description": application.business_description,
        "country_code": application.country_code,
        "website_url": application.website_url,
        "application_data": application.application_data,
    }


def scoped_permission(user, permission, publisher, context=None):
    return AuthorizationService().has_scoped_permission(user, permission, {"type": "publisher", "id": str(publisher.id)}, context)


def active_membership(user, publisher, types=None):
    queryset = PublisherMembership.objects.filter(user=user, publisher=publisher, status="active")
    if types:
        queryset = queryset.filter(membership_type__in=types)
    return queryset.first()


class PublisherOnboardingService:
    def __init__(self):
        self.eligibility = EligibilityService()

    def create_application(self, user, data):
        self.eligibility.validate_user(user, "publishers.eligibility")
        unknown = set(data) - PUBLISHER_APPLICATION_EDITABLE
        if unknown:
            raise CreatorValidationError(f"Unsupported application fields: {', '.join(sorted(unknown))}")
        if PublisherApplication.objects.filter(
            applicant_user=user, status__in=("draft", "submitted", "pending_review", "in_review", "changes_requested"),
            proposed_legal_business_name__iexact=data.get("proposed_legal_business_name", ""),
        ).exists():
            raise CreatorConflictError("An active application already exists for this proposed publisher.")
        try:
            with transaction.atomic():
                profile = PublisherProfile.objects.create(
                    legal_business_name=data.get("proposed_legal_business_name", ""),
                    public_publisher_name=data.get("proposed_publisher_name", ""),
                    publisher_type=data.get("publisher_type", "educational_publisher"),
                    description=data.get("business_description", ""),
                    country_code=data.get("country_code", "TZ"),
                    official_website_url=data.get("website_url", ""),
                )
                validated_save(profile)
                application = PublisherApplication(
                    applicant_user=user, publisher_profile=profile,
                    proposed_publisher_name=data.get("proposed_publisher_name", ""),
                    proposed_legal_business_name=data.get("proposed_legal_business_name", ""),
                    publisher_type=data.get("publisher_type", "educational_publisher"),
                    business_description=data.get("business_description", ""),
                    country_code=data.get("country_code", "TZ"), website_url=data.get("website_url", ""),
                    application_data=data.get("application_data", {}),
                )
                validated_save(application)
                record_event("publisher.application_created", user, user, application, new_status="draft")
                return application
        except IntegrityError as exc:
            raise CreatorConflictError("A conflicting publisher application or profile already exists.") from exc

    def update_draft(self, user, application, data):
        if application.applicant_user_id != user.id:
            raise CreatorPermissionDenied("You can only modify your own publisher application.")
        if application.status not in {"draft", "changes_requested"}:
            raise CreatorConflictError("Only draft or change-requested applications can be edited.")
        unknown = set(data) - PUBLISHER_APPLICATION_EDITABLE
        if unknown:
            raise CreatorValidationError(f"Unsupported application fields: {', '.join(sorted(unknown))}")
        for field, value in data.items():
            setattr(application, field, value)
        validated_save(application)
        record_event("publisher.application_updated", user, user, application, metadata={"fields": sorted(data)})
        return application

    def submit(self, user, application):
        if application.applicant_user_id != user.id:
            raise CreatorPermissionDenied("You can only submit your own publisher application.")
        self.eligibility.validate_user(user, "publishers.eligibility")
        with transaction.atomic():
            application = PublisherApplication.objects.select_for_update(of=("self",)).select_related("publisher_profile").get(pk=application.pk)
            if application.status not in {"draft", "changes_requested"}:
                raise CreatorConflictError("This application cannot be submitted from its current state.")
            previous = application.status
            application.status = "pending_review"
            application.submitted_at = timezone.now()
            application.application_version += 1 if previous == "changes_requested" else 0
            application.submitted_snapshot = application_snapshot(application)
            application.save(update_fields=("status", "submitted_at", "application_version", "submitted_snapshot", "updated_at"))
            profile = application.publisher_profile
            profile.application_status = "pending_review"
            profile.legal_business_name = application.proposed_legal_business_name
            profile.public_publisher_name = application.proposed_publisher_name
            profile.publisher_type = application.publisher_type
            profile.description = application.business_description
            profile.country_code = application.country_code
            profile.official_website_url = application.website_url
            profile.save()
            PublisherVerificationCase.objects.get_or_create(
                publisher_profile=profile, application=application,
                defaults={"verification_type": "business_identity", "status": "pending", "submitted_at": timezone.now()},
            )
            profile.verification_status = "pending"
            profile.save(update_fields=("verification_status", "updated_at"))
            record_event("publisher.application_submitted", user, user, application, previous_status=previous, new_status="pending_review")
            return application

    def withdraw(self, user, application):
        if application.applicant_user_id != user.id:
            raise CreatorPermissionDenied("You can only withdraw your own application.")
        with transaction.atomic():
            application = PublisherApplication.objects.select_for_update().get(pk=application.pk)
            if application.status not in {"draft", "submitted", "pending_review", "in_review", "changes_requested"}:
                raise CreatorConflictError("This application can no longer be withdrawn.")
            previous = application.status
            application.status = "withdrawn"
            application.save(update_fields=("status", "updated_at"))
            application.publisher_profile.application_status = "withdrawn"
            application.publisher_profile.save(update_fields=("application_status", "updated_at"))
            record_event("publisher.application_withdrawn", user, user, application, previous_status=previous, new_status="withdrawn")
            return application

    def update_profile(self, user, publisher, data, context=None):
        if not active_membership(user, publisher) or not scoped_permission(user, "publishers.profile.update_own", publisher, context):
            raise CreatorPermissionDenied("Publisher profile update permission is required.")
        unknown = set(data) - PUBLISHER_PROFILE_EDITABLE
        if unknown:
            raise CreatorValidationError(f"Unsupported publisher fields: {', '.join(sorted(unknown))}")
        if {"verification_status", "application_status", "operational_status", "business_registration_reference", "tax_reference"} & set(data):
            raise CreatorPermissionDenied("Protected legal, verification or operational fields cannot be updated here.")
        if "public_profile_status" in data:
            if data["public_profile_status"] not in {"hidden", "limited", "public"}:
                raise CreatorValidationError("Invalid public profile status.")
            if data["public_profile_status"] != "hidden" and not (
                publisher.operational_status == "active" and publisher.application_status == "approved" and publisher.verification_status == "verified"
            ):
                raise CreatorPermissionDenied("Only approved active verified publishers can enable public visibility.")
        for field, value in data.items():
            setattr(publisher, field, value)
        validated_save(publisher)
        record_event("publisher.profile_updated", user, user, publisher, metadata={"fields": sorted(data)})
        return publisher


class PublisherVerificationService:
    def __init__(self, media_adapter=None):
        self.media_adapter = media_adapter or PrivateMediaAdapter()

    def submit_evidence(self, user, case, data):
        application = case.application
        if not application or application.applicant_user_id != user.id:
            membership = active_membership(user, case.publisher_profile, ("owner", "manager", "authorized_representative"))
            if not membership:
                raise CreatorPermissionDenied("You cannot submit evidence for this publisher.")
        if case.status in {"verified", "rejected", "revoked"}:
            raise CreatorConflictError("Evidence cannot be added to a closed verification case.")
        media_reference = data.get("media_asset_reference")
        reference = validate_controlled_evidence_reference(data.get("evidence_reference", ""))
        if media_reference:
            self.media_adapter.validate_evidence_reference(user, media_reference, data.get("evidence_type"))
        evidence = PublisherVerificationEvidence(
            verification_case=case, evidence_type=data.get("evidence_type", "business_identity"),
            media_asset_reference=media_reference or None, evidence_reference=reference,
            issuing_authority_reference=data.get("issuing_authority_reference", "")[:180],
            expiry_date=data.get("expiry_date"), safe_metadata={},
        )
        validated_save(evidence)
        if case.status in {"pending", "changes_requested"}:
            case.status = "in_review" if case.assigned_reviewer_id else "pending"
            case.submitted_at = timezone.now()
            case.save(update_fields=("status", "submitted_at", "updated_at"))
        record_event("publisher.verification_evidence_submitted", user, user, case, metadata={"evidence_type": evidence.evidence_type})
        return evidence

    def review_evidence(self, reviewer, evidence, approve, reason_code="", context=None):
        application = evidence.verification_case.application
        if application and application.applicant_user_id == reviewer.id:
            raise CreatorPermissionDenied("Applicants cannot review their own publisher evidence.")
        permission = "publishers.verification.approve" if approve else "publishers.verification.reject"
        if not AuthorizationService().has_permission(reviewer, permission, context):
            raise CreatorPermissionDenied("Publisher review permission is required.")
        evidence.verification_status = "verified" if approve else "rejected"
        evidence.reviewed_at = timezone.now()
        evidence.reviewed_by = reviewer
        evidence.rejection_reason_code = "" if approve else reason_code
        evidence.save(update_fields=("verification_status", "reviewed_at", "reviewed_by", "rejection_reason_code", "updated_at"))
        record_event("publisher.evidence_approved" if approve else "publisher.evidence_rejected", reviewer, application.applicant_user if application else None, evidence.verification_case, reason_code=reason_code)
        return evidence

    def decide_case(self, reviewer, case, approve, reason_code="", context=None):
        application = case.application
        if application and application.applicant_user_id == reviewer.id:
            raise CreatorPermissionDenied("Applicants cannot decide their own publisher verification.")
        permission = "publishers.verification.approve" if approve else "publishers.verification.reject"
        if not AuthorizationService().has_permission(reviewer, permission, context):
            raise CreatorPermissionDenied("Publisher verification decision permission is required.")
        with transaction.atomic():
            case = PublisherVerificationCase.objects.select_for_update(of=("self",)).select_related("publisher_profile", "application").get(pk=case.pk)
            if approve:
                config = EligibilityService().policy("publishers.verification_requirements")
                required = set(config.get("publisher_required_evidence_types", config.get("required_evidence_types", [])))
                if config.get("verification_required", True) and not required:
                    raise CreatorValidationError("Publisher verification requirements are not configured by the product owner.")
                approved_types = set(case.evidence.filter(verification_status="verified").values_list("evidence_type", flat=True))
                if not required.issubset(approved_types):
                    raise CreatorValidationError("Required verified publisher evidence is incomplete.")
                case.status = "verified"
            else:
                if not reason_code:
                    raise CreatorValidationError("A rejection reason code is required.")
                case.status = "rejected"
            case.completed_at = timezone.now()
            case.reviewed_by = reviewer
            case.decision_reason_code = reason_code
            case.save(update_fields=("status", "completed_at", "reviewed_by", "decision_reason_code", "updated_at"))
            case.publisher_profile.verification_status = case.status
            case.publisher_profile.save(update_fields=("verification_status", "updated_at"))
            record_event("publisher.verified" if approve else "publisher.verification_rejected", reviewer, application.applicant_user if application else None, case, new_status=case.status, reason_code=reason_code)
            return case


class PublisherReviewService:
    def assert_reviewer(self, reviewer, permission, context=None):
        if not AuthorizationService().has_permission(reviewer, permission, context):
            raise CreatorPermissionDenied("Publisher review permission is required.")

    def assign_reviewer(self, actor, application, reviewer, context=None):
        self.assert_reviewer(actor, "publishers.verification.review", context)
        if reviewer.id == application.applicant_user_id:
            raise CreatorValidationError("An applicant cannot review their own publisher application.")
        if not AuthorizationService().has_permission(reviewer, "publishers.verification.review", context):
            raise CreatorValidationError("The selected reviewer does not hold publisher review permission.")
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
        record_event("publisher.reviewer_assigned", actor, application.applicant_user, application, new_status=application.status)
        return application

    def request_changes(self, reviewer, application, notes, reason_code="changes_required", context=None):
        self.assert_reviewer(reviewer, "publishers.verification.review", context)
        if reviewer.id == application.applicant_user_id:
            raise CreatorPermissionDenied("Applicants cannot request changes on their own publisher application.")
        if application.status not in {"pending_review", "in_review"}:
            raise CreatorConflictError("Changes can only be requested while the application is under review.")
        previous = application.status
        application.status = "changes_requested"
        application.decision_notes = notes[:2000]
        application.decision_reason_code = reason_code
        application.decision_by = reviewer
        application.decision_at = timezone.now()
        application.save(update_fields=("status", "decision_notes", "decision_reason_code", "decision_by", "decision_at", "updated_at"))
        application.publisher_profile.application_status = "changes_requested"
        application.publisher_profile.save(update_fields=("application_status", "updated_at"))
        record_event("publisher.changes_requested", reviewer, application.applicant_user, application, previous_status=previous, new_status="changes_requested", reason_code=reason_code, reason=notes)
        return application

    def _activation_requirements(self, application):
        profile = application.publisher_profile
        user = application.applicant_user
        if not user.is_active or user.account_status != "active":
            raise CreatorValidationError("The applicant account is not active.")
        if profile.operational_status in {"suspended", "deactivated", "closed"}:
            raise CreatorConflictError("The publisher operational state blocks activation.")
        case = application.verification_cases.order_by("-created_at").first()
        if not case or case.status != "verified":
            raise CreatorValidationError("Required publisher verification is incomplete.")
        ok, missing = PublisherAgreementService().publisher_requirements_met(profile)
        if not ok:
            raise CreatorValidationError("Required publisher agreements have not been accepted.")
        return profile

    def approve(self, reviewer, application, reason_code="approved", notes="", context=None):
        self.assert_reviewer(reviewer, "publishers.verification.approve", context)
        if reviewer.id == application.applicant_user_id:
            raise CreatorPermissionDenied("Applicants cannot approve their own publisher application.")
        try:
            with transaction.atomic():
                application = PublisherApplication.objects.select_for_update(of=("self",)).select_related("publisher_profile", "applicant_user").get(pk=application.pk)
                if application.status not in {"pending_review", "in_review"}:
                    raise CreatorConflictError("This application is not awaiting an approval decision.")
                profile = self._activation_requirements(application)
                now = timezone.now()
                previous = application.status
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
                membership_service = PublisherMembershipService()
                membership_service.activate_initial_owner(application.applicant_user, profile)
                PublisherStatusHistory.objects.create(publisher_profile=profile, actor=reviewer, previous_status="onboarding", new_status="active", reason_code=reason_code, reason=notes[:1000])
                record_event("publisher.approved", reviewer, application.applicant_user, application, previous_status=previous, new_status="approved", reason_code=reason_code)
                return application
        except IntegrityError as exc:
            raise CreatorConflictError("A conflicting publisher approval already exists.") from exc

    def reject(self, reviewer, application, reason_code, notes="", context=None):
        self.assert_reviewer(reviewer, "publishers.verification.reject", context)
        if reviewer.id == application.applicant_user_id:
            raise CreatorPermissionDenied("Applicants cannot reject their own publisher application.")
        if not reason_code:
            raise CreatorValidationError("A rejection reason code is required.")
        application.status = "rejected"
        application.decision_by = reviewer
        application.decision_at = timezone.now()
        application.decision_reason_code = reason_code
        application.decision_notes = notes[:2000]
        application.save(update_fields=("status", "decision_by", "decision_at", "decision_reason_code", "decision_notes", "updated_at"))
        application.publisher_profile.application_status = "rejected"
        application.publisher_profile.save(update_fields=("application_status", "updated_at"))
        record_event("publisher.rejected", reviewer, application.applicant_user, application, new_status="rejected", reason_code=reason_code, reason=notes)
        return application


class PublisherMembershipService:
    def role_for_type(self, membership_type):
        return Role.objects.get(code=ROLE_BY_MEMBERSHIP[membership_type], is_active=True)

    def activate_initial_owner(self, user, publisher):
        with transaction.atomic():
            membership, created = PublisherMembership.objects.get_or_create(
                publisher=publisher, user=user,
                defaults={"membership_type": "owner", "status": "active", "accepted_at": timezone.now(), "valid_from": timezone.now()},
            )
            if not created and membership.status != "active":
                membership.status = "active"
                membership.accepted_at = timezone.now()
                membership.valid_from = timezone.now()
                membership.save(update_fields=("status", "accepted_at", "valid_from", "updated_at"))
            assignment = RoleAssignmentService().assign_role_as_system(
                user, self.role_for_type("owner"), scope_type="publisher", scope_id=publisher.id,
                reason="initial approved publisher owner", system_source="module05.publisher_activation",
            )
            membership.rbac_assignment_reference = assignment.id
            membership.save(update_fields=("rbac_assignment_reference", "updated_at"))
            record_event("publisher.initial_owner_activated", None, user, membership, new_status="active")
            return membership

    def invite(self, actor, publisher, invitee, membership_type, context=None):
        if actor.id == invitee.id:
            raise CreatorPermissionDenied("Publisher members cannot invite or appoint themselves.")
        actor_membership = active_membership(actor, publisher, ("owner", "manager"))
        if not actor_membership or not scoped_permission(actor, "publishers.members.invite", publisher, context):
            raise CreatorPermissionDenied("Publisher member invitation permission is required.")
        if membership_type in {"owner", "authorized_representative"} and actor_membership.membership_type != "owner":
            raise CreatorPermissionDenied("Only an active owner can invite owners or authorized representatives.")
        if publisher.operational_status != "active":
            raise CreatorConflictError("Publisher membership cannot be changed while the publisher is not active.")
        if not invitee.is_active or invitee.account_status != "active":
            raise CreatorValidationError("The invitee account is not active.")
        config = EligibilityService().policy("publishers.membership")
        if not config.get("allow_multiple_publishers_per_user", True) and PublisherMembership.objects.filter(user=invitee, status="active").exclude(publisher=publisher).exists():
            raise CreatorConflictError("Platform policy does not allow this user to join multiple publishers.")
        hours = int(config.get("invitation_expiry_hours", 72))
        try:
            membership = PublisherMembership.objects.create(
                publisher=publisher, user=invitee, membership_type=membership_type, status="pending",
                invited_by=actor, invitation_expires_at=timezone.now() + timedelta(hours=hours),
            )
        except IntegrityError as exc:
            raise CreatorConflictError("A live membership or invitation already exists for this user.") from exc
        record_event("publisher.member_invited", actor, invitee, membership, new_status="pending", metadata={"membership_type": membership_type})
        return membership

    def accept(self, user, membership):
        if membership.user_id != user.id:
            raise CreatorPermissionDenied("Only the invited user can accept this invitation.")
        with transaction.atomic():
            membership = PublisherMembership.objects.select_for_update(of=("self",)).select_related("publisher").get(pk=membership.pk)
            if membership.status != "pending":
                raise CreatorConflictError("This membership invitation is not pending.")
            if membership.invitation_expires_at and membership.invitation_expires_at <= timezone.now():
                membership.status = "expired"
                membership.save(update_fields=("status", "updated_at"))
                raise CreatorConflictError("This membership invitation has expired.")
            if membership.publisher.operational_status != "active":
                raise CreatorConflictError("The publisher is not active.")
            membership.status = "active"
            membership.accepted_at = timezone.now()
            membership.valid_from = timezone.now()
            membership.save(update_fields=("status", "accepted_at", "valid_from", "updated_at"))
            assignment = RoleAssignmentService().assign_role_as_system(
                user, self.role_for_type(membership.membership_type), scope_type="publisher", scope_id=membership.publisher_id,
                reason=f"publisher membership {membership.id}", system_source="module05.publisher_membership",
            )
            membership.rbac_assignment_reference = assignment.id
            membership.save(update_fields=("rbac_assignment_reference", "updated_at"))
            record_event("publisher.member_accepted", user, user, membership, previous_status="pending", new_status="active")
            return membership

    def revoke(self, actor, membership, reason_code="membership_revoked", context=None):
        publisher = membership.publisher
        if not active_membership(actor, publisher, ("owner", "manager")) or not scoped_permission(actor, "publishers.members.revoke", publisher, context):
            raise CreatorPermissionDenied("Publisher membership revocation permission is required.")
        with transaction.atomic():
            membership = PublisherMembership.objects.select_for_update(of=("self",)).select_related("publisher").get(pk=membership.pk)
            if membership.status not in {"pending", "active", "suspended"}:
                return membership
            if membership.membership_type == "owner" and membership.status == "active":
                owners = PublisherMembership.objects.filter(publisher=publisher, membership_type="owner", status="active").exclude(pk=membership.pk).count()
                if owners == 0:
                    raise CreatorConflictError("The last active publisher owner cannot be removed without an approved replacement.")
            previous = membership.status
            membership.status = "revoked"
            membership.revoked_at = timezone.now()
            membership.revoked_by = actor
            membership.save(update_fields=("status", "revoked_at", "revoked_by", "updated_at"))
            if membership.rbac_assignment_reference:
                assignment = UserRoleAssignment.objects.filter(id=membership.rbac_assignment_reference, status="active").first()
                if assignment:
                    RoleAssignmentService().revoke_assignment_as_system(assignment, reason=reason_code, system_source="module05.publisher_membership")
            record_event("publisher.member_revoked", actor, membership.user, membership, previous_status=previous, new_status="revoked", reason_code=reason_code)
            return membership

    def change_membership(self, actor, membership, new_type, context=None):
        publisher = membership.publisher
        if actor.id == membership.user_id:
            raise CreatorPermissionDenied("Publisher members cannot change their own membership type.")
        if not active_membership(actor, publisher, ("owner", "manager")) or not scoped_permission(actor, "publishers.members.manage", publisher, context):
            raise CreatorPermissionDenied("Publisher membership management permission is required.")
        if new_type not in ROLE_BY_MEMBERSHIP:
            raise CreatorValidationError("Unsupported publisher membership type.")
        if new_type == "owner":
            raise CreatorPermissionDenied("Use the explicit ownership-transfer workflow to create an owner.")
        actor_membership = active_membership(actor, publisher, ("owner", "manager"))
        if membership.membership_type == "owner" and (not actor_membership or actor_membership.membership_type != "owner"):
            raise CreatorPermissionDenied("Only an active owner can demote another owner.")
        with transaction.atomic():
            membership = PublisherMembership.objects.select_for_update().select_related("publisher").get(pk=membership.pk)
            if membership.status != "active":
                raise CreatorConflictError("Only active memberships can be changed.")
            if membership.membership_type == "owner" and new_type != "owner":
                owners = PublisherMembership.objects.filter(publisher=publisher, membership_type="owner", status="active").exclude(pk=membership.pk).count()
                if owners == 0:
                    raise CreatorConflictError("The last active publisher owner cannot be demoted without an approved replacement.")
            old_type = membership.membership_type
            if old_type == new_type:
                return membership
            service = RoleAssignmentService()
            if membership.rbac_assignment_reference:
                assignment = UserRoleAssignment.objects.filter(id=membership.rbac_assignment_reference, status="active").first()
                if assignment:
                    service.revoke_assignment_as_system(assignment, reason=f"membership type changed to {new_type}", system_source="module05.publisher_membership")
            membership.membership_type = new_type
            assignment = service.assign_role_as_system(membership.user, self.role_for_type(new_type), scope_type="publisher", scope_id=publisher.id, reason="publisher membership type changed", system_source="module05.publisher_membership")
            membership.rbac_assignment_reference = assignment.id
            membership.save(update_fields=("membership_type", "rbac_assignment_reference", "updated_at"))
            record_event("publisher.membership_changed", actor, membership.user, membership, previous_status=old_type, new_status=new_type)
            return membership

    def initiate_ownership_transfer(self, actor, publisher, target_membership, context=None):
        owner = active_membership(actor, publisher, ("owner",))
        if not owner or not scoped_permission(actor, "publishers.ownership.transfer", publisher, context):
            raise CreatorPermissionDenied("Publisher ownership transfer permission is required.")
        if target_membership.publisher_id != publisher.id or target_membership.status != "active":
            raise CreatorValidationError("Ownership can only transfer to an active member of this publisher.")
        if target_membership.user_id == actor.id:
            raise CreatorValidationError("Ownership is already held by this user.")
        event = record_event(
            "publisher.ownership_transfer_initiated", actor, target_membership.user, target_membership,
            new_status="pending", metadata={"publisher": str(publisher.id), "current_owner_membership": str(owner.id)},
        )
        return event

    def accept_ownership_transfer(self, user, target_membership):
        if target_membership.user_id != user.id:
            raise CreatorPermissionDenied("Only the nominated member can accept ownership.")
        cutoff = timezone.now() - timedelta(hours=72)
        initiated = CreatorOnboardingEvent.objects.filter(
            event_type="publisher.ownership_transfer_initiated", target_id=target_membership.id, created_at__gte=cutoff,
        ).order_by("-created_at").first()
        if not initiated:
            raise CreatorNotFound("No active ownership transfer invitation was found.")
        completed = CreatorOnboardingEvent.objects.filter(
            event_type__in=("publisher.ownership_transferred", "publisher.ownership_transfer_cancelled"), target_id=target_membership.id, created_at__gt=initiated.created_at,
        ).exists()
        if completed:
            raise CreatorConflictError("This ownership transfer invitation is no longer active.")
        with transaction.atomic():
            target = PublisherMembership.objects.select_for_update(of=("self",)).select_related("publisher").get(pk=target_membership.pk)
            publisher = target.publisher
            if target.status != "active" or publisher.operational_status != "active":
                raise CreatorConflictError("Ownership transfer is not currently allowed.")
            old_owners = list(PublisherMembership.objects.select_for_update().filter(publisher=publisher, membership_type="owner", status="active"))
            if not old_owners:
                raise CreatorConflictError("No current active owner was found.")
            service = RoleAssignmentService()
            for old in old_owners:
                if old.rbac_assignment_reference:
                    assignment = UserRoleAssignment.objects.filter(id=old.rbac_assignment_reference, status="active").first()
                    if assignment:
                        service.revoke_assignment_as_system(assignment, reason="ownership transferred", system_source="module05.publisher_ownership")
                old.membership_type = "manager"
                manager_assignment = service.assign_role_as_system(old.user, self.role_for_type("manager"), scope_type="publisher", scope_id=publisher.id, reason="former owner after ownership transfer", system_source="module05.publisher_ownership")
                old.rbac_assignment_reference = manager_assignment.id
                old.save(update_fields=("membership_type", "rbac_assignment_reference", "updated_at"))
            if target.rbac_assignment_reference:
                assignment = UserRoleAssignment.objects.filter(id=target.rbac_assignment_reference, status="active").first()
                if assignment:
                    service.revoke_assignment_as_system(assignment, reason="ownership accepted", system_source="module05.publisher_ownership")
            target.membership_type = "owner"
            owner_assignment = service.assign_role_as_system(user, self.role_for_type("owner"), scope_type="publisher", scope_id=publisher.id, reason="ownership transfer accepted", system_source="module05.publisher_ownership")
            target.rbac_assignment_reference = owner_assignment.id
            target.save(update_fields=("membership_type", "rbac_assignment_reference", "updated_at"))
            record_event("publisher.ownership_transferred", user, user, target, previous_status="pending", new_status="active")
            return target


class PublisherStatusService:
    def suspend(self, actor, publisher, reason_code, reason="", context=None):
        if not AuthorizationService().has_permission(actor, "publishers.profile.suspend", context):
            raise CreatorPermissionDenied("Publisher suspension permission is required.")
        with transaction.atomic():
            publisher = PublisherProfile.objects.select_for_update().get(pk=publisher.pk)
            if publisher.operational_status == "suspended":
                return publisher
            previous = publisher.operational_status
            publisher.operational_status = "suspended"
            publisher.suspended_at = timezone.now()
            publisher.public_profile_status = "hidden"
            publisher.save()
            service = RoleAssignmentService()
            for membership in publisher.memberships.filter(status="active"):
                if membership.rbac_assignment_reference:
                    assignment = UserRoleAssignment.objects.filter(id=membership.rbac_assignment_reference, status="active").first()
                    if assignment:
                        service.revoke_assignment_as_system(assignment, reason=f"publisher suspension {reason_code}", system_source="module05.publisher_suspension")
                membership.status = "suspended"
                membership.save(update_fields=("status", "updated_at"))
            PublisherStatusHistory.objects.create(publisher_profile=publisher, actor=actor, previous_status=previous, new_status="suspended", reason_code=reason_code, reason=reason[:1000])
            record_event("publisher.suspended", actor, None, publisher, previous_status=previous, new_status="suspended", reason_code=reason_code)
            return publisher

    def restore(self, actor, publisher, reason="", context=None):
        if not AuthorizationService().has_permission(actor, "publishers.profile.restore", context):
            raise CreatorPermissionDenied("Publisher restoration permission is required.")
        with transaction.atomic():
            publisher = PublisherProfile.objects.select_for_update().get(pk=publisher.pk)
            if publisher.operational_status != "suspended":
                raise CreatorConflictError("Only suspended publishers can be restored.")
            if publisher.application_status != "approved":
                raise CreatorConflictError("Only approved publishers can be restored.")
            previous = publisher.operational_status
            publisher.operational_status = "active"
            publisher.save(update_fields=("operational_status", "updated_at"))
            service = RoleAssignmentService()
            membership_service = PublisherMembershipService()
            for membership in publisher.memberships.filter(status="suspended"):
                membership.status = "active"
                membership.save(update_fields=("status", "updated_at"))
                assignment = service.assign_role_as_system(membership.user, membership_service.role_for_type(membership.membership_type), scope_type="publisher", scope_id=publisher.id, reason="publisher restored", system_source="module05.publisher_restore")
                membership.rbac_assignment_reference = assignment.id
                membership.save(update_fields=("rbac_assignment_reference", "updated_at"))
            PublisherStatusHistory.objects.create(publisher_profile=publisher, actor=actor, previous_status=previous, new_status="active", reason=reason[:1000])
            record_event("publisher.restored", actor, None, publisher, previous_status=previous, new_status="active")
            return publisher
