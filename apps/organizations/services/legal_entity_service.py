from django.db import transaction
from django.utils import timezone

from apps.organizations.adapters.access_control.module_03_adapter import (
    Module03AccessControlAdapter,
)
from apps.organizations.exceptions import (
    OrganizationConflictError,
    OrganizationPermissionDenied,
    OrganizationValidationError,
)
from apps.organizations.models import LegalEntity, LegalEntityHistory, LegalEntityVerificationCase
from apps.organizations.services.address_utils import upsert_address
from apps.organizations.services.organization_audit_service import OrganizationAuditService
from apps.organizations.services.validation_utils import full_clean_or_raise

MATERIAL_FIELDS = {
    "legal_name",
    "legal_form",
    "registration_country_code",
    "registration_number",
    "tax_reference",
    "registered_address",
    "incorporation_date",
    "registration_authority_reference",
}


class LegalEntityService:
    def __init__(self):
        self.access = Module03AccessControlAdapter()
        self.audit = OrganizationAuditService()

    def assert_organization_permission(self, actor, organization, permission, context=None):
        if not self.access.has_scoped_permission(
            actor, permission, "organization", organization.id, context
        ):
            raise OrganizationPermissionDenied(
                "Legal entity organization-scoped permission is required."
            )

    def create(self, actor, organization, data, *, context=None):
        self.assert_organization_permission(actor, organization, "legal_entities.create", context)
        if organization.operational_status != "active":
            raise OrganizationConflictError(
                "Legal entities can only be created for an active organization."
            )
        with transaction.atomic():
            registered_address = upsert_address(data.get("registered_address"))
            entity = LegalEntity(
                organization=organization,
                legal_name=data.get("legal_name", ""),
                legal_form=data.get("legal_form", ""),
                registration_country_code=(
                    data.get("registration_country_code") or organization.country_code
                ).upper(),
                registered_address=registered_address,
                incorporation_date=data.get("incorporation_date"),
                registration_authority_reference=data.get("registration_authority_reference", ""),
                created_by=actor,
                updated_by=actor,
            )
            entity.set_registration_number(data.get("registration_number", ""))
            entity.set_tax_reference(data.get("tax_reference", ""))
            full_clean_or_raise(entity, "Legal entity validation failed.")
            entity.save()
            LegalEntityHistory.objects.create(
                legal_entity=entity,
                actor=actor,
                change_type="created",
                new_values={"legal_name": entity.legal_name, "legal_form": entity.legal_form},
            )
            self.audit.record(
                "legal_entity.created",
                actor=actor,
                obj=entity,
                organization=organization,
                new_state={"legal_name": entity.legal_name, "legal_form": entity.legal_form},
            )
            return entity

    def update(self, actor, entity, data, *, reason="", context=None):
        self.assert_organization_permission(
            actor, entity.organization, "legal_entities.update", context
        )
        if entity.organization.operational_status != "active":
            raise OrganizationConflictError(
                "Legal entities cannot be changed while the organization is not active."
            )
        forbidden = set(data) - MATERIAL_FIELDS
        if forbidden:
            raise OrganizationValidationError(
                "Unsupported or protected legal entity fields.",
                details={"fields": sorted(forbidden)},
            )
        material_sensitive = {
            "registration_number",
            "tax_reference",
            "legal_name",
            "registration_country_code",
            "legal_form",
        }
        with transaction.atomic():
            entity = LegalEntity.objects.select_for_update().get(pk=entity.pk)
            data = dict(data)
            if "registered_address" in data:
                data["registered_address"] = upsert_address(
                    data["registered_address"], existing=entity.registered_address
                )
            previous = {}
            new_values = {}
            for field, value in data.items():
                if field == "registration_number":
                    previous[field] = "[redacted]" if entity.registration_number else ""
                    entity.set_registration_number(value)
                    new_values[field] = "[redacted]" if value else ""
                elif field == "tax_reference":
                    previous[field] = "[redacted]" if entity.tax_reference else ""
                    entity.set_tax_reference(value)
                    new_values[field] = "[redacted]" if value else ""
                else:
                    previous[field] = str(getattr(entity, field) or "")
                    setattr(entity, field, value)
                    new_values[field] = str(value or "")
            entity.updated_by = actor
            if entity.verification_status == "verified" and material_sensitive & set(data):
                entity.verification_status = "pending"
                entity.verified_at = None
                entity.verified_by = None
                LegalEntityVerificationCase.objects.create(
                    legal_entity=entity,
                    verification_type="legal_identity",
                    status="pending",
                )
            full_clean_or_raise(entity, "Legal entity validation failed.")
            entity.save()
            LegalEntityHistory.objects.create(
                legal_entity=entity,
                actor=actor,
                change_type="material_change" if material_sensitive & set(data) else "updated",
                previous_values=previous,
                new_values=new_values,
                reason=reason[:1000],
            )
            self.audit.record(
                "legal_entity.changed",
                actor=actor,
                obj=entity,
                organization=entity.organization,
                previous_state=previous,
                new_state=new_values,
                reason=reason,
            )
            return entity

    def submit_verification(self, actor, entity, *, context=None):
        self.assert_organization_permission(
            actor, entity.organization, "legal_entities.update", context
        )
        if entity.verification_status in {"verified", "in_review"}:
            return entity
        with transaction.atomic():
            entity = LegalEntity.objects.select_for_update().get(pk=entity.pk)
            entity.verification_status = "pending"
            entity.operational_status = "pending_verification"
            entity.save(update_fields=("verification_status", "operational_status", "updated_at"))
            case = LegalEntityVerificationCase.objects.create(
                legal_entity=entity,
                verification_type="legal_identity",
                status="pending",
                submitted_at=timezone.now(),
            )
            self.audit.record(
                "legal_entity.verification_submitted",
                actor=actor,
                obj=case,
                organization=entity.organization,
                new_state={"status": "pending"},
            )
            return entity

    def mark_verified(self, actor, entity, *, context=None):
        if not self.access.has_permission(actor, "legal_entities.verify", context):
            raise OrganizationPermissionDenied("Legal entity verification permission is required.")
        if entity.created_by_id == actor.id:
            raise OrganizationPermissionDenied(
                "Legal entity creators cannot verify their own legal entity records."
            )
        with transaction.atomic():
            entity = LegalEntity.objects.select_for_update().get(pk=entity.pk)
            entity.verification_status = "verified"
            entity.operational_status = "verified"
            entity.verified_at = timezone.now()
            entity.verified_by = actor
            entity.save(
                update_fields=(
                    "verification_status",
                    "operational_status",
                    "verified_at",
                    "verified_by",
                    "updated_at",
                )
            )
            self.audit.record(
                "legal_entity.verified",
                actor=actor,
                obj=entity,
                organization=entity.organization,
                new_state={"verification_status": "verified"},
            )
            return entity
