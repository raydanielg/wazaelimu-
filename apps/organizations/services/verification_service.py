from django.db import transaction
from django.utils import timezone

from apps.organizations.adapters.access_control.module_03_adapter import (
    Module03AccessControlAdapter,
)
from apps.organizations.adapters.media.module_11_adapter import Module11EvidenceMediaAdapter
from apps.organizations.exceptions import (
    OrganizationConflictError,
    OrganizationPermissionDenied,
    OrganizationValidationError,
)
from apps.organizations.models import (
    InstitutionVerificationCase,
    InstitutionVerificationEvidence,
    LegalEntityVerificationCase,
    LegalEntityVerificationEvidence,
    OrganizationVerificationCase,
    OrganizationVerificationEvidence,
)
from apps.organizations.services.organization_audit_service import OrganizationAuditService

CASES = {
    "organization": OrganizationVerificationCase,
    "legal_entity": LegalEntityVerificationCase,
    "institution": InstitutionVerificationCase,
}
EVIDENCE = {
    "organization": OrganizationVerificationEvidence,
    "legal_entity": LegalEntityVerificationEvidence,
    "institution": InstitutionVerificationEvidence,
}


class VerificationService:
    def __init__(self):
        self.access = Module03AccessControlAdapter()
        self.media = Module11EvidenceMediaAdapter()
        self.audit = OrganizationAuditService()

    def object_scope(self, case):
        if hasattr(case, "organization_id"):
            return case.organization, "organization", case.organization_id
        if hasattr(case, "institution_id"):
            return case.institution, "institution", case.institution_id
        return case.legal_entity, "legal_entity", case.legal_entity_id

    def can_submit(self, actor, case, context=None):
        if hasattr(case, "organization_id"):
            return self.access.has_scoped_permission(
                actor, "organizations.update_own", "organization", case.organization_id, context
            )
        if hasattr(case, "institution_id"):
            return self.access.has_scoped_permission(
                actor,
                "institutions.manage_verification",
                "institution",
                case.institution_id,
                context,
            )
        return self.access.has_scoped_permission(
            actor,
            "legal_entities.update",
            "organization",
            case.legal_entity.organization_id,
            context,
        )

    def get_or_create_open_case(self, actor, owner, kind, *, create=True, context=None):
        if kind == "organization":
            model = OrganizationVerificationCase
            lookup = {"organization": owner}
            verification_type = "organizational_identity"
        elif kind == "institution":
            model = InstitutionVerificationCase
            lookup = {"institution": owner}
            verification_type = "institution_identity"
        elif kind == "legal_entity":
            model = LegalEntityVerificationCase
            lookup = {"legal_entity": owner}
            verification_type = "legal_identity"
        else:
            raise OrganizationValidationError("Unsupported verification object type.")
        case = (
            model.objects.filter(**lookup)
            .exclude(status__in=("verified", "rejected", "revoked", "expired"))
            .order_by("-created_at")
            .first()
        )
        if case is None:
            if not create:
                return None
            case = model.objects.create(
                **lookup, verification_type=verification_type, status="pending"
            )
        if not self.can_submit(actor, case, context):
            raise OrganizationPermissionDenied("Verification access permission is required.")
        return case

    def submit_evidence(self, actor, case, data, *, context=None):
        if not self.can_submit(actor, case, context):
            raise OrganizationPermissionDenied(
                "Verification evidence submission permission is required."
            )
        if case.status in {"verified", "revoked", "expired"}:
            raise OrganizationConflictError(
                "Evidence cannot be added to a closed verification case."
            )
        if data.get("media_asset_reference"):
            self.media.validate_evidence_asset(
                data["media_asset_reference"], owner_reference=str(case.id)
            )
        if not data.get("media_asset_reference") and not data.get("evidence_reference"):
            raise OrganizationValidationError(
                "A media asset reference or controlled evidence reference is required."
            )
        if isinstance(case, OrganizationVerificationCase):
            model = OrganizationVerificationEvidence
        elif isinstance(case, InstitutionVerificationCase):
            model = InstitutionVerificationEvidence
        else:
            model = LegalEntityVerificationEvidence
        with transaction.atomic():
            evidence = model.objects.create(
                verification_case=case,
                evidence_type=data.get("evidence_type", case.verification_type),
                media_asset_reference=data.get("media_asset_reference"),
                evidence_reference=data.get("evidence_reference", ""),
                issuing_authority_reference=data.get("issuing_authority_reference", ""),
                expiry_date=data.get("expiry_date"),
                safe_metadata=data.get("safe_metadata", {}),
            )
            evidence.full_clean()
            evidence.save()
            if case.status in {"pending", "changes_requested"}:
                case.status = "in_review"
                case.started_at = case.started_at or timezone.now()
                case.save(update_fields=("status", "started_at", "updated_at"))
            self.audit.record(
                "verification.evidence_submitted",
                actor=actor,
                obj=evidence,
                new_state={"case": str(case.id), "evidence_type": evidence.evidence_type},
            )
            return evidence

    def review_evidence(self, actor, evidence, decision, *, reason_code="", context=None):
        case = evidence.verification_case
        if not self.access.has_permission(
            actor, "organizations.admin.review", context
        ) and not self.access.has_permission(actor, "institutions.admin.review", context):
            raise OrganizationPermissionDenied("Verification review permission is required.")
        owner = (
            getattr(case, "organization", None)
            or getattr(case, "institution", None)
            or getattr(case, "legal_entity", None)
        )
        if getattr(owner, "created_by_id", None) == actor.id:
            raise OrganizationPermissionDenied("Reviewers cannot approve records they created.")
        if decision not in {"verified", "rejected", "changes_requested"}:
            raise OrganizationValidationError("Unsupported evidence decision.")
        with transaction.atomic():
            evidence = evidence.__class__.objects.select_for_update().get(pk=evidence.pk)
            evidence.verification_status = decision
            evidence.reviewed_at = timezone.now()
            evidence.reviewed_by = actor
            evidence.rejection_reason_code = reason_code[:80]
            evidence.save()
            self.audit.record(
                "verification.evidence_reviewed",
                actor=actor,
                obj=evidence,
                previous_state={"status": "pending"},
                new_state={"status": decision},
                reason_code=reason_code,
            )
            return evidence

    def complete_case(self, actor, case, decision, *, reason_code="", notes="", context=None):
        if decision not in {"verified", "rejected", "changes_requested", "revoked"}:
            raise OrganizationValidationError("Unsupported verification decision.")
        if not self.access.has_permission(
            actor, "organizations.admin.review", context
        ) and not self.access.has_permission(actor, "institutions.admin.review", context):
            raise OrganizationPermissionDenied("Verification completion permission is required.")
        owner = (
            getattr(case, "organization", None)
            or getattr(case, "institution", None)
            or getattr(case, "legal_entity", None)
        )
        if getattr(owner, "created_by_id", None) == actor.id:
            raise OrganizationPermissionDenied(
                "Reviewers cannot complete verification for records they created."
            )
        with transaction.atomic():
            case = case.__class__.objects.select_for_update().get(pk=case.pk)
            if case.status in {"verified", "revoked", "expired"}:
                raise OrganizationConflictError("This verification case is already closed.")
            previous = case.status
            case.status = decision
            case.reviewed_by = actor
            case.completed_at = timezone.now()
            case.decision_reason_code = reason_code[:80]
            case.internal_notes = notes[:2000]
            case.save()
            if hasattr(case, "organization"):
                owner = case.organization
                owner.verification_status = decision
                update_fields = ["verification_status", "updated_at"]
                if decision == "verified" and owner.public_visibility == "hidden":
                    owner.public_visibility = "limited"
                    update_fields.append("public_visibility")
                owner.save(update_fields=tuple(update_fields))
            elif hasattr(case, "institution"):
                owner = case.institution
                owner.verification_status = decision
                update_fields = ["verification_status", "updated_at"]
                if decision == "verified" and owner.public_visibility == "hidden":
                    owner.public_visibility = "limited"
                    update_fields.append("public_visibility")
                owner.save(update_fields=tuple(update_fields))
            else:
                owner = case.legal_entity
                owner.verification_status = decision
                owner.operational_status = (
                    "verified"
                    if decision == "verified"
                    else "changes_requested"
                    if decision == "changes_requested"
                    else "rejected"
                    if decision == "rejected"
                    else owner.operational_status
                )
                owner.verified_at = timezone.now() if decision == "verified" else None
                owner.verified_by = actor if decision == "verified" else None
                owner.save()
            self.audit.record(
                "verification.status_changed",
                actor=actor,
                obj=case,
                previous_state={"status": previous},
                new_state={"status": decision},
                reason_code=reason_code,
            )
            return case
