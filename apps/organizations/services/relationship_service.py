from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.organizations.adapters.access_control.module_03_adapter import (
    Module03AccessControlAdapter,
)
from apps.organizations.adapters.creator_publisher.module_05_adapter import (
    Module05CreatorPublisherAdapter,
)
from apps.organizations.exceptions import (
    OrganizationConflictError,
    OrganizationPermissionDenied,
    OrganizationValidationError,
)
from apps.organizations.models import OrganizationCreatorAffiliation, OrganizationPublisherLink
from apps.organizations.services.organization_audit_service import OrganizationAuditService


class RelationshipService:
    def __init__(self):
        self.access = Module03AccessControlAdapter()
        self.module05 = Module05CreatorPublisherAdapter()
        self.audit = OrganizationAuditService()

    def assert_relationship_permission(self, actor, organization, permission, context=None):
        if not self.access.has_scoped_permission(
            actor, permission, "organization", organization.id, context
        ):
            raise OrganizationPermissionDenied("Organization relationship permission is required.")

    def link_publisher(self, actor, organization, publisher_id, relationship_type, *, context=None):
        self.assert_relationship_permission(
            actor, organization, "organizations.publishers.link", context
        )
        publisher = self.module05.get_publisher(publisher_id)
        if not self.module05.publisher_linkable(publisher):
            raise OrganizationValidationError(
                "The selected publisher is not approved and linkable."
            )
        if organization.operational_status != "active":
            raise OrganizationConflictError("The organization must be active.")
        try:
            with transaction.atomic():
                link = OrganizationPublisherLink.objects.create(
                    organization=organization,
                    publisher_profile=publisher,
                    relationship_type=relationship_type,
                    status="active",
                    approved_by=actor,
                    approved_at=timezone.now(),
                    valid_from=timezone.now(),
                )
                self.audit.record(
                    "organization.publisher_linked",
                    actor=actor,
                    obj=link,
                    organization=organization,
                    new_state={
                        "publisher": str(publisher.id),
                        "relationship_type": relationship_type,
                    },
                )
                return link
        except IntegrityError as exc:
            raise OrganizationConflictError(
                "A live publisher link already exists for this organization and publisher."
            ) from exc

    def revoke_publisher_link(self, actor, link, *, context=None):
        self.assert_relationship_permission(
            actor, link.organization, "organizations.publishers.unlink", context
        )
        with transaction.atomic():
            link = OrganizationPublisherLink.objects.select_for_update().get(pk=link.pk)
            if link.status in {"revoked", "expired"}:
                return link
            link.status = "revoked"
            link.revoked_at = timezone.now()
            link.revoked_by = actor
            link.save(update_fields=("status", "revoked_at", "revoked_by", "updated_at"))
            self.audit.record(
                "organization.publisher_unlinked",
                actor=actor,
                obj=link,
                organization=link.organization,
                new_state={"status": "revoked"},
            )
            return link

    def affiliate_creator(self, actor, organization, creator_id, affiliation_type, *, context=None):
        self.assert_relationship_permission(
            actor, organization, "organizations.creators.affiliate", context
        )
        creator = self.module05.get_creator(creator_id)
        if not self.module05.creator_affiliatable(creator):
            raise OrganizationValidationError(
                "The selected creator is not approved and affiliatable."
            )
        if organization.operational_status != "active":
            raise OrganizationConflictError("The organization must be active.")
        try:
            with transaction.atomic():
                approved_at = timezone.now()
                affiliation = OrganizationCreatorAffiliation.objects.create(
                    organization=organization,
                    creator_profile=creator,
                    affiliation_type=affiliation_type,
                    status="active",
                    created_by=actor,
                    approved_by=actor,
                    approved_at=approved_at,
                    valid_from=approved_at,
                )
                self.audit.record(
                    "organization.creator_affiliated",
                    actor=actor,
                    obj=affiliation,
                    organization=organization,
                    new_state={"creator": str(creator.id), "affiliation_type": affiliation_type},
                )
                return affiliation
        except IntegrityError as exc:
            raise OrganizationConflictError(
                "A live creator affiliation already exists for this organization and creator."
            ) from exc

    def revoke_creator_affiliation(self, actor, affiliation, *, context=None):
        self.assert_relationship_permission(
            actor, affiliation.organization, "organizations.creators.revoke_affiliation", context
        )
        with transaction.atomic():
            affiliation = OrganizationCreatorAffiliation.objects.select_for_update().get(
                pk=affiliation.pk
            )
            if affiliation.status in {"revoked", "expired"}:
                return affiliation
            affiliation.status = "revoked"
            affiliation.revoked_at = timezone.now()
            affiliation.revoked_by = actor
            affiliation.save(update_fields=("status", "revoked_at", "revoked_by", "updated_at"))
            self.audit.record(
                "organization.creator_affiliation_revoked",
                actor=actor,
                obj=affiliation,
                organization=affiliation.organization,
                new_state={"status": "revoked"},
            )
            return affiliation
