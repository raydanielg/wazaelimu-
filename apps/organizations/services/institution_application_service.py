from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.organizations.adapters.access_control.module_03_adapter import (
    Module03AccessControlAdapter,
)
from apps.organizations.adapters.identity.module_02_adapter import Module02IdentityAdapter
from apps.organizations.constants import ACTIVE_APPLICATION_STATUSES
from apps.organizations.exceptions import (
    OrganizationConflictError,
    OrganizationPermissionDenied,
    OrganizationValidationError,
)
from apps.organizations.models import (
    Institution,
    InstitutionApplication,
    InstitutionVerificationCase,
)
from apps.organizations.services.institution_membership_service import InstitutionMembershipService
from apps.organizations.services.organization_audit_service import OrganizationAuditService
from apps.organizations.services.validation_utils import full_clean_or_raise

APPLICATION_EDITABLE = {
    "proposed_legal_entity",
    "proposed_institution_name",
    "institution_type",
    "country_code",
    "location_reference",
    "application_data",
}


class InstitutionApplicationService:
    def __init__(self):
        self.access = Module03AccessControlAdapter()
        self.identity = Module02IdentityAdapter()
        self.audit = OrganizationAuditService()

    def assert_application_authority(self, user, organization, context=None):
        allowed = self.access.has_scoped_permission(
            user, "organizations.manage_institutions", "organization", organization.id, context
        ) or self.access.has_permission(user, "institutions.admin.manage", context)
        if not allowed:
            raise OrganizationPermissionDenied("Institution registration permission is required.")

    def create(self, user, organization, data, *, context=None):
        self.identity.requires_verified_identity(user)
        self.assert_application_authority(user, organization, context)
        if organization.operational_status != "active":
            raise OrganizationConflictError(
                "Institutions can only be registered under an active organization."
            )
        payload = {field: data.get(field) for field in APPLICATION_EDITABLE if field in data}
        if not payload.get("proposed_institution_name") or not payload.get("institution_type"):
            raise OrganizationValidationError("Institution name and type are required.")
        payload.setdefault("country_code", organization.country_code)
        legal_entity = payload.get("proposed_legal_entity")
        if legal_entity and legal_entity.organization_id != organization.id:
            raise OrganizationValidationError(
                "The proposed legal entity must belong to this organization."
            )
        try:
            with transaction.atomic():
                application = InstitutionApplication.objects.create(
                    applicant_user=user,
                    proposed_organization=organization,
                    **payload,
                )
                full_clean_or_raise(application, "Institution application validation failed.")
                self.audit.record(
                    "institution.application_created",
                    actor=user,
                    obj=application,
                    organization=organization,
                    new_state={
                        "status": application.status,
                        "proposed_institution_name": application.proposed_institution_name,
                    },
                )
                return application
        except IntegrityError as exc:
            raise OrganizationConflictError(
                "A matching active institution application already exists."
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
            application = InstitutionApplication.objects.select_for_update().get(pk=application.pk)
            legal_entity = data.get("proposed_legal_entity", application.proposed_legal_entity)
            if (
                legal_entity
                and legal_entity.organization_id != application.proposed_organization_id
            ):
                raise OrganizationValidationError(
                    "The proposed legal entity must belong to this organization."
                )
            for field, value in data.items():
                setattr(application, field, value)
            application.version += 1
            full_clean_or_raise(application, "Institution application validation failed.")
            application.save()
            self.audit.record(
                "institution.application_updated",
                actor=user,
                obj=application,
                organization=application.proposed_organization,
                new_state={"version": application.version, "fields": sorted(data)},
            )
            return application

    def submit(self, user, application):
        if application.applicant_user_id != user.id:
            raise OrganizationPermissionDenied("Only the applicant can submit this application.")
        with transaction.atomic():
            application = InstitutionApplication.objects.select_for_update().get(pk=application.pk)
            if application.status in {"submitted", "pending_review", "in_review"}:
                return application
            if application.status not in {"draft", "changes_requested"}:
                raise OrganizationConflictError(
                    "This application cannot be submitted in its current state."
                )
            application.status = "submitted"
            application.submitted_at = timezone.now()
            application.submitted_snapshot = {
                "proposed_organization": str(application.proposed_organization_id),
                "proposed_legal_entity": str(application.proposed_legal_entity_id or ""),
                "proposed_institution_name": application.proposed_institution_name,
                "institution_type": application.institution_type,
                "country_code": application.country_code,
                "application_data": application.application_data,
                "version": application.version,
            }
            application.save()
            self.audit.record(
                "institution.application_submitted",
                actor=user,
                obj=application,
                organization=application.proposed_organization,
                new_state={"status": "submitted"},
            )
            return application

    def withdraw(self, user, application):
        if application.applicant_user_id != user.id:
            raise OrganizationPermissionDenied("Only the applicant can withdraw this application.")
        if application.status not in ACTIVE_APPLICATION_STATUSES:
            raise OrganizationConflictError("Only an active application can be withdrawn.")
        previous = application.status
        application.status = "withdrawn"
        application.save(update_fields=("status", "updated_at"))
        self.audit.record(
            "institution.application_withdrawn",
            actor=user,
            obj=application,
            organization=application.proposed_organization,
            previous_state={"status": previous},
            new_state={"status": "withdrawn"},
        )
        return application

    def _reviewer_allowed(self, actor, application, permission, context):
        if actor.id == application.applicant_user_id:
            raise OrganizationPermissionDenied(
                "Applicants cannot approve or reject their own institution applications."
            )
        if not self.access.has_permission(actor, permission, context):
            raise OrganizationPermissionDenied(
                "Institution application review permission is required."
            )

    def assign_reviewer(self, actor, application, reviewer, *, context=None):
        if not self.access.has_permission(actor, "institutions.admin.review", context):
            raise OrganizationPermissionDenied(
                "Institution review administration permission is required."
            )
        if reviewer.id == application.applicant_user_id:
            raise OrganizationValidationError(
                "An applicant cannot review their own institution application."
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
            "institution.application_reviewer_assigned",
            actor=actor,
            subject_user=reviewer,
            obj=application,
            organization=application.proposed_organization,
            new_state={"assigned_reviewer": str(reviewer.id), "status": application.status},
        )
        return application

    def request_changes(self, actor, application, *, reason_code, notes="", context=None):
        self._reviewer_allowed(actor, application, "institutions.review", context)
        with transaction.atomic():
            application = InstitutionApplication.objects.select_for_update().get(pk=application.pk)
            if application.status not in {"submitted", "pending_review", "in_review"}:
                raise OrganizationConflictError("Changes can only be requested during review.")
            previous = application.status
            application.status = "changes_requested"
            application.reviewed_at = timezone.now()
            application.decision_by = actor
            application.decision_reason_code = reason_code[:80]
            application.internal_notes = notes[:2000]
            application.save()
            self.audit.record(
                "institution.application_changes_requested",
                actor=actor,
                obj=application,
                organization=application.proposed_organization,
                previous_state={"status": previous},
                new_state={"status": "changes_requested"},
                reason_code=reason_code,
            )
            return application

    def approve(self, actor, application, *, reason_code="approved", notes="", context=None):
        self._reviewer_allowed(actor, application, "institutions.approve", context)
        with transaction.atomic():
            application = InstitutionApplication.objects.select_for_update().get(pk=application.pk)
            application = InstitutionApplication.objects.select_related(
                "applicant_user", "proposed_organization", "proposed_legal_entity"
            ).get(pk=application.pk)
            if application.status not in {
                "submitted",
                "pending_review",
                "in_review",
            }:
                raise OrganizationConflictError(
                    "Only a resubmitted application under active review can be approved."
                )
            organization = application.proposed_organization
            if organization.operational_status != "active":
                raise OrganizationConflictError(
                    "The parent organization must be active before institution approval."
                )
            now = timezone.now()
            institution = Institution.objects.create(
                organization=organization,
                legal_entity=application.proposed_legal_entity,
                name=application.proposed_institution_name,
                public_name=application.proposed_institution_name,
                institution_type=application.institution_type,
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
            application.institution = institution
            application.status = "approved"
            application.reviewed_at = now
            application.decision_by = actor
            application.decision_reason_code = reason_code[:80]
            application.internal_notes = notes[:2000]
            application.save()
            InstitutionVerificationCase.objects.create(
                institution=institution,
                application=application,
                verification_type="institution_identity",
                status="pending",
                submitted_at=now,
            )
            InstitutionMembershipService().create_membership(
                institution,
                application.applicant_user,
                "institution_owner",
                invited_by=actor,
                reason="institution application approved",
            )
            self.audit.record(
                "institution.application_approved",
                actor=actor,
                obj=application,
                organization=organization,
                institution=institution,
                previous_state={"status": previous},
                new_state={"status": "approved", "institution": str(institution.id)},
                reason_code=reason_code,
            )
            return application

    def reject(self, actor, application, *, reason_code, notes="", context=None):
        if not reason_code:
            raise OrganizationValidationError("A rejection reason code is required.")
        self._reviewer_allowed(actor, application, "institutions.reject", context)
        application = InstitutionApplication.objects.select_for_update().get(pk=application.pk)
        if application.status not in {
            "submitted",
            "pending_review",
            "in_review",
            "changes_requested",
        }:
            raise OrganizationConflictError("Only an application under review can be rejected.")
        previous = application.status
        application.status = "rejected"
        application.reviewed_at = timezone.now()
        application.decision_by = actor
        application.decision_reason_code = reason_code[:80]
        application.internal_notes = notes[:2000]
        application.save()
        self.audit.record(
            "institution.application_rejected",
            actor=actor,
            obj=application,
            organization=application.proposed_organization,
            previous_state={"status": previous},
            new_state={"status": "rejected"},
            reason_code=reason_code,
        )
        return application
