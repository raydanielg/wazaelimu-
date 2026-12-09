from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.organizations.adapters.access_control.module_03_adapter import (
    Module03AccessControlAdapter,
)
from apps.organizations.adapters.identity.module_02_adapter import Module02IdentityAdapter
from apps.organizations.constants import ACTIVE_APPLICATION_STATUSES
from apps.organizations.exceptions import (
    OrganizationConflictError,
    OrganizationNotFound,
    OrganizationPermissionDenied,
    OrganizationValidationError,
)
from apps.organizations.models import (
    Organization,
    OrganizationApplication,
    OrganizationVerificationCase,
)
from apps.organizations.services.organization_audit_service import OrganizationAuditService
from apps.organizations.services.organization_membership_service import (
    OrganizationMembershipService,
)
from apps.organizations.services.validation_utils import full_clean_or_raise

APPLICATION_EDITABLE = {
    "proposed_name",
    "proposed_type",
    "country_code",
    "description",
    "website_url",
    "initial_contact_reference",
    "application_data",
}


class OrganizationApplicationService:
    def __init__(self):
        self.access = Module03AccessControlAdapter()
        self.identity = Module02IdentityAdapter()
        self.audit = OrganizationAuditService()

    def create(self, user, data):
        if not self.access.has_permission(user, "organizations.create"):
            raise OrganizationPermissionDenied("Organization application permission is required.")
        self.identity.requires_verified_identity(user)
        payload = {field: data.get(field) for field in APPLICATION_EDITABLE if field in data}
        missing = [
            field
            for field in ("proposed_name", "proposed_type", "country_code")
            if not payload.get(field)
        ]
        if missing:
            raise OrganizationValidationError(
                "Required organization application fields are missing.", details={"fields": missing}
            )
        try:
            with transaction.atomic():
                application = OrganizationApplication.objects.create(applicant_user=user, **payload)
                full_clean_or_raise(application, "Organization application validation failed.")
                self.audit.record(
                    "organization.application_created",
                    actor=user,
                    obj=application,
                    new_state={
                        "status": application.status,
                        "proposed_name": application.proposed_name,
                    },
                )
                return application
        except IntegrityError as exc:
            raise OrganizationConflictError(
                "A matching active organization application already exists."
            ) from exc

    def update_draft(self, user, application, data):
        if application.applicant_user_id != user.id:
            raise OrganizationPermissionDenied("Only the applicant can edit this application.")
        if application.status not in {"draft", "changes_requested"}:
            raise OrganizationConflictError(
                "Only draft or changes-requested applications can be edited."
            )
        forbidden = set(data) - APPLICATION_EDITABLE
        if forbidden:
            raise OrganizationValidationError(
                "Unsupported application fields.", details={"fields": sorted(forbidden)}
            )
        with transaction.atomic():
            application = OrganizationApplication.objects.select_for_update().get(pk=application.pk)
            for field, value in data.items():
                setattr(application, field, value)
            application.application_version += 1
            full_clean_or_raise(application, "Organization application validation failed.")
            application.save()
            self.audit.record(
                "organization.application_updated",
                actor=user,
                obj=application,
                new_state={"version": application.application_version, "fields": sorted(data)},
            )
            return application

    def submit(self, user, application):
        if application.applicant_user_id != user.id:
            raise OrganizationPermissionDenied("Only the applicant can submit this application.")
        with transaction.atomic():
            application = OrganizationApplication.objects.select_for_update().get(pk=application.pk)
            if application.status in {"submitted", "pending_review", "in_review"}:
                return application
            if application.status not in {"draft", "changes_requested"}:
                raise OrganizationConflictError(
                    "This application cannot be submitted in its current state."
                )
            application.status = "submitted"
            application.submitted_at = timezone.now()
            application.submitted_snapshot = {
                "proposed_name": application.proposed_name,
                "proposed_type": application.proposed_type,
                "country_code": application.country_code,
                "description": application.description,
                "website_url": application.website_url,
                "application_data": application.application_data,
                "application_version": application.application_version,
            }
            application.save()
            self.audit.record(
                "organization.application_submitted",
                actor=user,
                obj=application,
                previous_state={"status": "draft_or_changes_requested"},
                new_state={"status": "submitted"},
            )
            return application

    def withdraw(self, user, application):
        if application.applicant_user_id != user.id:
            raise OrganizationPermissionDenied("Only the applicant can withdraw this application.")
        with transaction.atomic():
            application = OrganizationApplication.objects.select_for_update().get(pk=application.pk)
            if application.status not in ACTIVE_APPLICATION_STATUSES:
                raise OrganizationConflictError("Only an active application can be withdrawn.")
            previous = application.status
            application.status = "withdrawn"
            application.save(update_fields=("status", "updated_at"))
            self.audit.record(
                "organization.application_withdrawn",
                actor=user,
                obj=application,
                previous_state={"status": previous},
                new_state={"status": "withdrawn"},
            )
            return application

    def assign_reviewer(self, actor, application, reviewer, *, context=None):
        if not self.access.has_permission(actor, "organizations.admin.review", context):
            raise OrganizationPermissionDenied(
                "Organization review administration permission is required."
            )
        if reviewer.id == application.applicant_user_id:
            raise OrganizationValidationError(
                "An applicant cannot review their own organization application."
            )
        if application.status not in {
            "submitted",
            "pending_review",
            "in_review",
            "changes_requested",
        }:
            raise OrganizationConflictError(
                "A reviewer can only be assigned to an active review workflow."
            )
        application.assigned_reviewer = reviewer
        if application.status == "submitted":
            application.status = "pending_review"
        application.save(update_fields=("assigned_reviewer", "status", "updated_at"))
        self.audit.record(
            "organization.application_reviewer_assigned",
            actor=actor,
            subject_user=reviewer,
            obj=application,
            new_state={"assigned_reviewer": str(reviewer.id), "status": application.status},
        )
        return application

    def _reviewer_allowed(self, actor, application, permission, context):
        if actor.id == application.applicant_user_id:
            raise OrganizationPermissionDenied(
                "Applicants cannot approve or reject their own organization applications."
            )
        if not self.access.has_permission(actor, permission, context):
            raise OrganizationPermissionDenied(
                "Organization application review permission is required."
            )
        if (
            application.assigned_reviewer_id
            and application.assigned_reviewer_id != actor.id
            and not self.access.has_permission(actor, "organizations.admin.review", context)
        ):
            raise OrganizationPermissionDenied("This application is assigned to another reviewer.")

    def request_changes(self, actor, application, *, reason_code, notes="", context=None):
        self._reviewer_allowed(actor, application, "organizations.review", context)
        with transaction.atomic():
            application = OrganizationApplication.objects.select_for_update().get(pk=application.pk)
            if application.status not in {"submitted", "pending_review", "in_review"}:
                raise OrganizationConflictError("Changes can only be requested during review.")
            previous = application.status
            application.status = "changes_requested"
            application.decision_by = actor
            application.decision_at = timezone.now()
            application.decision_reason_code = reason_code[:80]
            application.decision_notes = notes[:2000]
            application.save()
            self.audit.record(
                "organization.application_changes_requested",
                actor=actor,
                obj=application,
                previous_state={"status": previous},
                new_state={"status": "changes_requested"},
                reason_code=reason_code,
            )
            return application

    def approve(self, actor, application, *, reason_code="approved", notes="", context=None):
        self._reviewer_allowed(actor, application, "organizations.approve", context)
        with transaction.atomic():
            application = (
                OrganizationApplication.objects.select_for_update()
                .select_related("applicant_user")
                .get(pk=application.pk)
            )
            if application.status not in {
                "submitted",
                "pending_review",
                "in_review",
            }:
                raise OrganizationConflictError(
                    "Only a resubmitted application under active review can be approved."
                )
            now = timezone.now()
            organization = Organization.objects.create(
                display_name=application.proposed_name,
                organization_type=application.proposed_type,
                description=application.description,
                website_url=application.website_url,
                country_code=application.country_code.upper(),
                operational_status="active",
                application_status="approved",
                verification_status="pending",
                public_visibility="hidden",
                approved_at=now,
                approved_by=actor,
                activated_at=now,
                created_by=application.applicant_user,
                updated_by=actor,
            )
            previous = application.status
            application.organization = organization
            application.status = "approved"
            application.decision_by = actor
            application.decision_at = now
            application.decision_reason_code = reason_code[:80]
            application.decision_notes = notes[:2000]
            application.save()
            OrganizationVerificationCase.objects.create(
                organization=organization,
                application=application,
                verification_type="organizational_identity",
                status="pending",
                submitted_at=now,
            )
            OrganizationMembershipService().create_membership(
                organization,
                application.applicant_user,
                "owner",
                invited_by=actor,
                reason="organization application approved",
            )
            self.audit.record(
                "organization.application_approved",
                actor=actor,
                obj=application,
                organization=organization,
                previous_state={"status": previous},
                new_state={"status": "approved", "organization": str(organization.id)},
                reason_code=reason_code,
            )
            return application

    def reject(self, actor, application, *, reason_code, notes="", context=None):
        if not reason_code:
            raise OrganizationValidationError("A rejection reason code is required.")
        self._reviewer_allowed(actor, application, "organizations.reject", context)
        with transaction.atomic():
            application = OrganizationApplication.objects.select_for_update().get(pk=application.pk)
            if application.status not in {
                "submitted",
                "pending_review",
                "in_review",
                "changes_requested",
            }:
                raise OrganizationConflictError("Only an application under review can be rejected.")
            previous = application.status
            application.status = "rejected"
            application.decision_by = actor
            application.decision_at = timezone.now()
            application.decision_reason_code = reason_code[:80]
            application.decision_notes = notes[:2000]
            application.save()
            self.audit.record(
                "organization.application_rejected",
                actor=actor,
                obj=application,
                previous_state={"status": previous},
                new_state={"status": "rejected"},
                reason_code=reason_code,
            )
            return application

    def get_for_applicant(self, user, application_id):
        application = OrganizationApplication.objects.filter(
            id=application_id, applicant_user=user
        ).first()
        if application is None:
            raise OrganizationNotFound("Organization application not found.")
        return application
