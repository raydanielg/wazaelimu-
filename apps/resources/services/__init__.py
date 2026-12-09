from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.html import strip_tags

from apps.creators.models import CreatorProfile, PublisherMembership, PublisherProfile
from apps.education_structure.services import TaxonomySnapshotService, TaxonomyValidationService
from apps.resources.integrations.media_adapter import MediaIntegrationAdapter
from apps.resources.models import (
    Resource,
    ResourceAuditEvent,
    ResourceContributor,
    ResourceEvent,
    ResourceMediaReference,
    ResourceRightsDeclaration,
    ResourceSeries,
    ResourceSeriesItem,
    ResourceSubmission,
    ResourceTypeDefinition,
    ResourceVersion,
)


def audit(actor, action, resource, version=None, previous=None, new=None, reason=""):
    return ResourceAuditEvent.objects.create(
        actor=actor,
        action=action,
        resource=resource,
        resource_version=version,
        previous_state=previous or {},
        new_state=new or {},
        reason=reason,
    )


def event(actor, etype, resource, version=None, payload=None):
    return ResourceEvent.objects.create(
        actor=actor,
        event_type=etype,
        resource=resource,
        resource_version=version,
        payload=payload or {},
    )


class OwnershipService:
    def validate(self, actor, owner_type, owner_id):
        if owner_type == "creator":
            profile = CreatorProfile.objects.filter(id=owner_id).first()
            if not profile or profile.user_id != actor.id:
                raise PermissionDenied("Creator ownership is invalid.")
            if not (
                profile.application_status == "approved"
                and profile.operational_status == "active"
                and profile.verification_status == "verified"
            ):
                raise ValidationError("Creator is not eligible to publish resources.")
            return profile
        if owner_type == "publisher":
            publisher = PublisherProfile.objects.filter(id=owner_id).first()
            if not publisher or not (
                publisher.application_status == "approved"
                and publisher.operational_status == "active"
                and publisher.verification_status == "verified"
            ):
                raise ValidationError("Publisher is not eligible to publish resources.")
            if not PublisherMembership.objects.filter(
                publisher=publisher,
                user=actor,
                status="active",
                membership_type__in=("owner", "manager", "editor", "authorized_representative"),
            ).exists():
                raise PermissionDenied("Actor is not authorized for this publisher.")
            return publisher
        raise ValidationError("Unsupported or unapproved resource owner type.")

    def owns(self, user, resource):
        try:
            self.validate(user, resource.owner_type, resource.owner_id)
            return True
        except Exception:
            return False


class ResourceMetadataValidationService:
    def validate(self, data, resource=None):
        errors = []
        title = (data.get("title") or "").strip()
        if not title:
            errors.append({"field": "title", "code": "required"})
        if len(title) > 240:
            errors.append({"field": "title", "code": "too_long"})
        pricing = data.get("pricing_mode", "free")
        try:
            amount = Decimal(str(data.get("proposed_price_amount", 0)))
        except (InvalidOperation, TypeError, ValueError):
            amount = Decimal("-1")
        if pricing == "free" and amount != 0:
            errors.append({"field": "proposed_price_amount", "code": "free_price_must_be_zero"})
        if pricing == "paid" and amount <= 0:
            errors.append({"field": "proposed_price_amount", "code": "paid_price_required"})
        if amount < 0:
            errors.append({"field": "proposed_price_amount", "code": "negative"})
        supported = tuple(getattr(settings, "RESOURCE_SUPPORTED_CURRENCIES", ("TZS",)))
        currency = (data.get("currency") or "TZS").upper()
        if currency not in supported:
            errors.append({"field": "currency", "code": "unsupported_currency"})
        language = data.get("language_code") or "en"
        if (
            not isinstance(language, str)
            or not 2 <= len(language.split("-")[0]) <= 3
            or not language.replace("-", "").isalpha()
        ):
            errors.append({"field": "language_code", "code": "invalid"})
        taxonomy = TaxonomyValidationService().validate(
            category_id=data.get("primary_category_id"),
            level_id=data.get("education_level_id"),
            subject_id=data.get("primary_subject_id"),
            curriculum_version_id=data.get("curriculum_version_id"),
            tag_ids=data.get("tag_ids", []),
        )
        errors += taxonomy["errors"]
        grade_results = []
        for grade_id in data.get("grade_level_ids") or []:
            one = TaxonomyValidationService().validate(
                level_id=data.get("education_level_id"),
                grade_id=grade_id,
                subject_id=data.get("primary_subject_id"),
                curriculum_version_id=data.get("curriculum_version_id"),
            )
            grade_results.append(one)
            errors += one["errors"]
        if len(set(map(str, data.get("tag_ids", [])))) != len(data.get("tag_ids", [])):
            errors.append({"field": "tags", "code": "duplicate"})
        if len(data.get("tag_ids", [])) > 20:
            errors.append({"field": "tags", "code": "too_many"})
        return {
            "valid": not errors,
            "errors": errors,
            "taxonomy": taxonomy,
            "grade_results": grade_results,
        }


class ResourceService:
    def __init__(self):
        self.ownership = OwnershipService()
        self.metadata = ResourceMetadataValidationService()

    def sanitize_metadata(self, data):
        cleaned = dict(data)
        for field in (
            "title",
            "short_description",
            "description",
            "intended_audience",
            "prerequisites",
            "learning_scope",
        ):
            if field in cleaned and cleaned[field] is not None:
                cleaned[field] = strip_tags(str(cleaned[field])).strip()
        outcomes = cleaned.get("learning_outcomes", [])
        if outcomes in (None, ""):
            outcomes = []
        if (
            not isinstance(outcomes, list)
            or len(outcomes) > 20
            or any(not isinstance(x, str) or len(x) > 500 for x in outcomes)
        ):
            raise ValidationError("Invalid learning outcomes.")
        cleaned["learning_outcomes"] = [
            strip_tags(x).strip() for x in outcomes if strip_tags(x).strip()
        ]
        if "currency" in cleaned:
            cleaned["currency"] = str(cleaned["currency"]).upper()
        return cleaned

    @transaction.atomic
    def create(self, actor, data):
        rtype = (
            ResourceTypeDefinition.objects.filter(
                id=data.get("resource_type_id"), status="active"
            ).first()
            or ResourceTypeDefinition.objects.filter(
                code=data.get("resource_type_code"), status="active"
            ).first()
        )
        if not rtype:
            raise ValidationError("Active resource type is required.")
        owner = self.ownership.validate(
            actor, data.get("owner_type", "creator"), data.get("owner_id")
        )
        data = self.sanitize_metadata(data)
        validation = self.metadata.validate(data)
        if not validation["valid"]:
            raise ValidationError(validation["errors"])
        resource = Resource.objects.create(
            owner_type=data.get("owner_type", "creator"),
            owner_id=owner.id,
            primary_creator_profile_id=owner.id
            if data.get("owner_type", "creator") == "creator"
            else None,
            submitted_by_user=actor,
            resource_type=rtype,
            title=data["title"].strip(),
            short_description=data.get("short_description", ""),
            description=data.get("description", ""),
            primary_category_id=data.get("primary_category_id"),
            education_level_id=data.get("education_level_id"),
            primary_subject_id=data.get("primary_subject_id"),
            curriculum_version_id=data.get("curriculum_version_id"),
            language_code=data.get("language_code", "en"),
            learning_outcomes=data.get("learning_outcomes", []),
            intended_audience=data.get("intended_audience", ""),
            prerequisites=data.get("prerequisites", ""),
            learning_scope=data.get("learning_scope", ""),
            pricing_mode=data.get("pricing_mode", "free"),
            proposed_price_amount=data.get("proposed_price_amount", 0),
            currency=(data.get("currency") or "TZS").upper(),
            created_by=actor,
            updated_by=actor,
        )
        from apps.resources.models import ResourceGradeTarget, ResourceTagAssignment

        ResourceTagAssignment.objects.bulk_create(
            [
                ResourceTagAssignment(resource=resource, tag_id=x)
                for x in dict.fromkeys(data.get("tag_ids", []))
            ]
        )
        ResourceGradeTarget.objects.bulk_create(
            [
                ResourceGradeTarget(
                    resource=resource,
                    grade_level_id=x,
                    curriculum_version_id=resource.curriculum_version_id,
                )
                for x in dict.fromkeys(data.get("grade_level_ids", []))
            ]
        )
        version = self.create_version_snapshot(
            actor, resource, 1, data.get("change_notes", "initial draft")
        )
        resource.current_draft_version = version
        resource.save(update_fields=("current_draft_version", "updated_at"))
        audit(actor, "resource.created", resource, version, new={"title": resource.title})
        event(actor, "resource.created", resource, version, {"resource_id": str(resource.id)})
        return resource

    def require_owner(self, actor, resource):
        self.ownership.validate(actor, resource.owner_type, resource.owner_id)
        return resource

    def create_version_snapshot(self, actor, resource, number=None, notes=""):
        with transaction.atomic():
            locked = Resource.objects.select_for_update().get(pk=resource.pk)
            number = number or (locked.versions.count() + 1)
            taxonomy = TaxonomySnapshotService().snapshot(
                category_id=locked.primary_category_id,
                level_id=locked.education_level_id,
                grade_id=None,
                subject_id=locked.primary_subject_id,
                curriculum_version_id=locked.curriculum_version_id,
                tag_ids=list(locked.tag_assignments.values_list("tag_id", flat=True)),
            )
            return ResourceVersion.objects.create(
                resource=locked,
                version_number=number,
                title_snapshot=locked.title,
                description_snapshot=locked.description,
                metadata_snapshot={
                    "short_description": locked.short_description,
                    "language_code": locked.language_code,
                    "learning_outcomes": locked.learning_outcomes,
                    "intended_audience": locked.intended_audience,
                    "prerequisites": locked.prerequisites,
                    "learning_scope": locked.learning_scope,
                },
                taxonomy_snapshot=taxonomy,
                pricing_snapshot={
                    "pricing_mode": locked.pricing_mode,
                    "amount": str(locked.proposed_price_amount),
                    "currency": locked.currency,
                },
                change_notes=notes,
                created_by=actor,
            )

    @transaction.atomic
    def update_draft(self, actor, resource, data):
        self.require_owner(actor, resource)
        if resource.lifecycle_status not in {"draft", "ready_for_submission", "changes_requested"}:
            raise ValidationError("Resource is not editable in its current lifecycle state.")
        merged = {
            **{
                k: getattr(resource, k)
                for k in (
                    "title",
                    "primary_category_id",
                    "education_level_id",
                    "primary_subject_id",
                    "curriculum_version_id",
                    "pricing_mode",
                    "proposed_price_amount",
                )
            },
            **data,
        }
        data = self.sanitize_metadata(data)
        merged = self.sanitize_metadata(merged)
        validation = self.metadata.validate(merged, resource)
        if not validation["valid"]:
            raise ValidationError(validation["errors"])
        old = {"title": resource.title, "price": str(resource.proposed_price_amount)}
        editable = (
            "title",
            "short_description",
            "description",
            "primary_category_id",
            "education_level_id",
            "primary_subject_id",
            "curriculum_version_id",
            "language_code",
            "learning_outcomes",
            "intended_audience",
            "prerequisites",
            "learning_scope",
            "pricing_mode",
            "proposed_price_amount",
            "currency",
        )
        if "slug" in data and data["slug"] != resource.slug:
            from apps.resources.models import ResourceSlugHistory

            ResourceSlugHistory.objects.create(
                resource=resource, old_slug=resource.slug, changed_by=actor
            )
            editable += ("slug",)
        for k in editable:
            if k in data:
                setattr(resource, k, data[k])
        resource.updated_by = actor
        resource.save()
        if "tag_ids" in data:
            from apps.resources.models import ResourceTagAssignment

            resource.tag_assignments.all().delete()
            ResourceTagAssignment.objects.bulk_create(
                [
                    ResourceTagAssignment(resource=resource, tag_id=x)
                    for x in dict.fromkeys(data.get("tag_ids", []))
                ]
            )
        if "grade_level_ids" in data:
            from apps.resources.models import ResourceGradeTarget

            resource.grade_targets.all().delete()
            ResourceGradeTarget.objects.bulk_create(
                [
                    ResourceGradeTarget(
                        resource=resource,
                        grade_level_id=x,
                        curriculum_version_id=resource.curriculum_version_id,
                    )
                    for x in dict.fromkeys(data.get("grade_level_ids", []))
                ]
            )
        if resource.current_draft_version:
            self.refresh_draft_snapshot(resource.current_draft_version, resource)
        audit(
            actor,
            "resource.draft.saved",
            resource,
            resource.current_draft_version,
            old,
            {"title": resource.title, "price": str(resource.proposed_price_amount)},
        )
        event(actor, "resource.draft.saved", resource, resource.current_draft_version)
        return resource

    def refresh_draft_snapshot(self, version, resource):
        if version.version_status != "draft" or version.locked_at:
            raise ValidationError("Only unlocked draft versions can be refreshed.")
        version.title_snapshot = resource.title
        version.description_snapshot = resource.description
        version.metadata_snapshot.update(
            {
                "short_description": resource.short_description,
                "language_code": resource.language_code,
                "learning_outcomes": resource.learning_outcomes,
                "intended_audience": resource.intended_audience,
                "prerequisites": resource.prerequisites,
                "learning_scope": resource.learning_scope,
            }
        )
        version.pricing_snapshot = {
            "pricing_mode": resource.pricing_mode,
            "amount": str(resource.proposed_price_amount),
            "currency": resource.currency,
        }
        version.taxonomy_snapshot = TaxonomySnapshotService().snapshot(
            category_id=resource.primary_category_id,
            level_id=resource.education_level_id,
            grade_id=None,
            subject_id=resource.primary_subject_id,
            curriculum_version_id=resource.curriculum_version_id,
            tag_ids=list(resource.tag_assignments.values_list("tag_id", flat=True)),
        )
        version.save()

    @transaction.atomic
    def create_revision(self, actor, resource):
        self.require_owner(actor, resource)
        if resource.lifecycle_status not in {"changes_requested", "published", "approved"}:
            raise ValidationError("A new revision is not permitted in this state.")
        v = self.create_version_snapshot(actor, resource, notes="revision draft")
        resource.current_draft_version = v
        resource.lifecycle_status = "draft"
        resource.save(update_fields=("current_draft_version", "lifecycle_status", "updated_at"))
        event(actor, "resource.version.created", resource, v)
        return v

    def declare_rights(self, actor, resource, data):
        self.require_owner(actor, resource)
        version = resource.current_draft_version
        if not version or version.version_status != "draft":
            raise ValidationError("Rights declarations require an editable draft version.")
        if not (data.get("ownership_declaration") or "").strip():
            raise ValidationError("ownership_declaration is required.")
        declaration = ResourceRightsDeclaration.objects.create(
            resource=resource,
            resource_version=version,
            rights_type=data.get("rights_type", "owner_declared"),
            ownership_declaration=data.get("ownership_declaration", ""),
            licence_name=data.get("licence_name", ""),
            licence_reference=data.get("licence_reference", ""),
            third_party_material_declared=bool(data.get("third_party_material_declared", False)),
            evidence_media_asset_id=data.get("evidence_media_asset_id"),
            declared_by_user=actor,
        )
        resource.rights_status = "declared"
        resource.save(update_fields=("rights_status", "updated_at"))
        version.rights_snapshot = {
            "rights_type": declaration.rights_type,
            "licence_name": declaration.licence_name,
            "licence_reference": declaration.licence_reference,
            "third_party_material_declared": declaration.third_party_material_declared,
            "declaration_version": declaration.declaration_version,
        }
        version.save(update_fields=("rights_snapshot", "updated_at"))
        audit(
            actor,
            "resource.rights.declared",
            resource,
            version,
            new={"rights_type": declaration.rights_type},
        )
        event(actor, "resource.rights.declared", resource, version)
        return declaration

    def attach_media(
        self, actor, resource, media_asset_id, role="original_content", is_primary=False
    ):
        self.require_owner(actor, resource)
        version = resource.current_draft_version
        if not version or version.version_status != "draft":
            raise ValidationError("Media can be attached only to an editable draft version.")
        ref = ResourceMediaReference.objects.create(
            resource_version=version,
            media_asset_id=media_asset_id,
            media_role=role,
            is_primary=is_primary,
        )
        version.media_reference_snapshot = [
            {
                "media_asset_id": str(x.media_asset_id),
                "media_role": x.media_role,
                "display_order": x.display_order,
                "is_primary": x.is_primary,
            }
            for x in version.media_references.all()
        ]
        version.save(update_fields=("media_reference_snapshot", "updated_at"))
        event(actor, "resource.media.attached", resource, version, {"media_role": role})
        return ref

    def add_contributor(
        self,
        actor,
        resource,
        contributor_type,
        contributor_id,
        role="author",
        display_order=0,
        attribution_notes="",
    ):
        self.require_owner(actor, resource)
        if resource.lifecycle_status not in {"draft", "ready_for_submission", "changes_requested"}:
            raise ValidationError(
                "Contributors can be changed only while the resource is editable."
            )
        if contributor_type == "creator":
            obj = CreatorProfile.objects.filter(id=contributor_id).first()
            if not obj:
                raise ValidationError("Contributor profile does not exist.")
            display = obj.public_creator_name or obj.user.get_full_name() or obj.user.email
        elif contributor_type == "user":
            from django.contrib.auth import get_user_model

            obj = get_user_model().objects.filter(id=contributor_id, is_active=True).first()
            if not obj:
                raise ValidationError("Contributor user does not exist or is inactive.")
            display = obj.get_full_name() or obj.email
        else:
            raise ValidationError("Unsupported contributor type.")
        c = ResourceContributor.objects.create(
            resource=resource,
            contributor_type=contributor_type,
            contributor_id=obj.id,
            display_name_snapshot=display[:180],
            contribution_role=role,
            display_order=display_order,
            attribution_notes=strip_tags(attribution_notes or ""),
        )
        audit(
            actor,
            "resource.contributor.added",
            resource,
            resource.current_draft_version,
            new={"contributor_type": contributor_type, "role": role},
        )
        event(
            actor,
            "resource.metadata.updated",
            resource,
            resource.current_draft_version,
            {"contributor_added": str(c.id)},
        )
        return c

    def create_series(self, actor, resource, description="", sequence_mode="ordered"):
        self.require_owner(actor, resource)
        if not resource.resource_type.supports_series_structure:
            raise ValidationError("Resource type does not support series structure.")
        return ResourceSeries.objects.create(
            resource=resource,
            series_description=strip_tags(description or ""),
            sequence_mode=sequence_mode,
        )

    def _series_contains(self, root, candidate, seen=None):
        seen = seen or set()
        if root.id in seen:
            return False
        seen.add(root.id)
        try:
            series = root.series_definition
        except ResourceSeries.DoesNotExist:
            return False
        for item in series.items.select_related("child_resource"):
            child = item.child_resource
            if child.id == candidate.id or self._series_contains(child, candidate, seen):
                return True
        return False

    @transaction.atomic
    def add_series_item(self, actor, parent, child, episode_number=None, display_order=0):
        self.require_owner(actor, parent)
        self.require_owner(actor, child)
        series = getattr(parent, "series_definition", None)
        if not series:
            raise ValidationError("Parent resource has no series definition.")
        if parent.id == child.id or self._series_contains(child, parent):
            raise ValidationError("Circular series relationship is not permitted.")
        if not parent.resource_type.supports_series_structure:
            raise ValidationError("Parent type is not series-capable.")
        item = ResourceSeriesItem.objects.create(
            series_resource=series,
            child_resource=child,
            episode_number=episode_number,
            display_order=display_order,
        )
        audit(
            actor,
            "resource.series.item_added",
            parent,
            parent.current_draft_version,
            new={"child_resource_id": str(child.id)},
        )
        return item


class SubmissionService:
    def validate_ready(self, resource):
        errors = []
        version = resource.current_draft_version
        if not version:
            errors.append({"field": "version", "code": "missing"})
        if (
            resource.rights_status != "declared"
            or not ResourceRightsDeclaration.objects.filter(
                resource=resource, resource_version=version, status="declared"
            ).exists()
        ):
            errors.append({"field": "rights", "code": "missing_declaration"})
        if (
            not version
            or not version.media_references.filter(media_role="original_content").exists()
        ):
            errors.append({"field": "media", "code": "original_content_required"})
        elif (
            not MediaIntegrationAdapter()
            .verify_asset_ready(
                str(
                    version.media_references.filter(media_role="original_content")
                    .first()
                    .media_asset_id
                )
            )
            .get("ready")
        ):
            errors.append({"field": "media", "code": "media_not_ready_or_unverifiable"})
        validation = ResourceMetadataValidationService().validate(
            {
                "title": resource.title,
                "primary_category_id": resource.primary_category_id,
                "education_level_id": resource.education_level_id,
                "primary_subject_id": resource.primary_subject_id,
                "curriculum_version_id": resource.curriculum_version_id,
                "pricing_mode": resource.pricing_mode,
                "proposed_price_amount": resource.proposed_price_amount,
            }
        )
        errors += validation["errors"]
        return {"valid": not errors, "errors": errors}

    @transaction.atomic
    def submit(self, actor, resource, idempotency_key=None):
        service = ResourceService()
        service.require_owner(actor, resource)
        existing = ResourceSubmission.objects.filter(
            resource=resource, submission_reference=idempotency_key or ""
        ).first()
        if existing:
            return existing
        ready = self.validate_ready(resource)
        if not ready["valid"]:
            raise ValidationError(ready["errors"])
        version = resource.current_draft_version
        version.version_status = "submitted"
        version.submitted_at = timezone.now()
        version.locked_at = timezone.now()
        version.save()
        reference = idempotency_key or f"res-sub-{resource.id}-{version.version_number}"
        submission, created = ResourceSubmission.objects.get_or_create(
            resource=resource,
            resource_version=version,
            submission_reference=reference,
            defaults={
                "submission_status": "submitted",
                "submitted_by": actor,
                "submitted_at": timezone.now(),
            },
        )
        if not created and submission.submission_status != "prepared":
            return submission
        submission.submission_status = "submitted"
        submission.submitted_by = actor
        submission.submitted_at = submission.submitted_at or timezone.now()
        submission.save()
        resource.lifecycle_status = "submitted"
        resource.submitted_at = submission.submitted_at
        resource.current_draft_version = None
        resource.save(
            update_fields=(
                "lifecycle_status",
                "submitted_at",
                "current_draft_version",
                "updated_at",
            )
        )
        audit(
            actor,
            "resource.submission.requested",
            resource,
            version,
            new={"submission_reference": submission.submission_reference},
        )
        event(
            actor,
            "resource.submission.requested",
            resource,
            version,
            {"submission_reference": submission.submission_reference},
        )

        def dispatch_moderation_intake():
            try:
                from apps.moderation.tasks import intake_resource_submission_task

                intake_resource_submission_task.delay(str(submission.id))
            except Exception:
                # Intake remains recoverable through moderation reconciliation; the
                # authoritative submission must not be rolled back by worker failure.
                import logging

                logging.getLogger(__name__).warning(
                    "Moderation intake dispatch failed", exc_info=True
                )

        transaction.on_commit(dispatch_moderation_intake)
        return submission

    def apply_moderation_status(self, submission, status, callback_event_id=None):
        allowed = {"under_review", "changes_requested", "approved", "rejected"}
        if status not in allowed:
            raise ValidationError("Unsupported moderation projection state.")
        if (
            callback_event_id
            and ResourceEvent.objects.filter(
                event_type="resource.moderation.status_changed",
                resource=submission.resource,
                payload__callback_event_id=callback_event_id,
            ).exists()
        ):
            return submission
        transitions = {
            "submitted": {"under_review"},
            "under_review": {"changes_requested", "approved", "rejected"},
            "changes_requested": set(),
            "approved": set(),
            "rejected": set(),
        }
        if status not in transitions.get(submission.submission_status, set()):
            raise ValidationError("Invalid moderation status transition.")
        submission.submission_status = status
        submission.last_status_sync_at = timezone.now()
        submission.save()
        v = submission.resource_version
        r = submission.resource
        mapping = {
            "under_review": "under_review",
            "changes_requested": "changes_requested",
            "approved": "approved",
            "rejected": "rejected",
        }
        v.version_status = mapping[status]
        r.lifecycle_status = mapping[status]
        if status == "approved":
            v.approved_at = timezone.now()
        v.save()
        r.save()
        event(
            None,
            "resource.moderation.status_changed",
            r,
            v,
            {"status": status, "callback_event_id": callback_event_id or ""},
        )
        return submission


class PublicationService:
    @transaction.atomic
    def publish(self, actor, resource):
        if resource.lifecycle_status != "approved":
            raise ValidationError("Only approved resources can be published.")
        version = (
            resource.versions.filter(version_status="approved").order_by("-version_number").first()
        )
        if not version:
            raise ValidationError("No approved resource version exists.")
        original = version.media_references.filter(media_role="original_content").first()
        if not original or not MediaIntegrationAdapter().verify_asset_ready(
            str(original.media_asset_id)
        ).get("ready"):
            raise ValidationError("Required media is not verified ready for publication.")
        resource.versions.filter(version_status="published").update(version_status="superseded")
        version.version_status = "published"
        version.published_at = timezone.now()
        version.save()
        resource.lifecycle_status = "published"
        resource.visibility_status = "public"
        resource.current_published_version = version
        resource.first_published_at = resource.first_published_at or timezone.now()
        resource.save()
        audit(actor, "resource.published", resource, version)
        event(actor, "resource.published", resource, version)
        return resource

    def suspend(self, actor, resource, reason=""):
        if resource.lifecycle_status not in {"published", "approved"}:
            raise ValidationError("Only published or approved resources can be suspended.")
        resource.lifecycle_status = "suspended"
        resource.visibility_status = "restricted"
        resource.save()
        audit(actor, "resource.suspended", resource, reason=reason)
        event(actor, "resource.suspended", resource, resource.current_published_version)
        return resource

    def restore_from_moderation(self, actor, resource, reason="", target_lifecycle="approved"):
        if resource.lifecycle_status != "suspended":
            raise ValidationError("Only suspended resources can be restored from moderation.")
        if target_lifecycle not in {"approved", "published"}:
            target_lifecycle = "approved"
        if target_lifecycle == "published" and not resource.current_published_version:
            target_lifecycle = "approved"
        resource.lifecycle_status = target_lifecycle
        resource.visibility_status = "public" if target_lifecycle == "published" else "private"
        resource.save()
        audit(actor, "resource.restored_from_moderation", resource, reason=reason)
        event(
            actor, "resource.restored_from_moderation", resource, resource.current_published_version
        )
        return resource

    def archive(self, actor, resource, reason=""):
        if resource.lifecycle_status == "archived":
            return resource
        resource.lifecycle_status = "archived"
        resource.visibility_status = "restricted"
        resource.archived_at = timezone.now()
        resource.save()
        audit(actor, "resource.archived", resource, reason=reason)
        event(actor, "resource.archived", resource, resource.current_published_version)
        return resource
