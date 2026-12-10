from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.notifications.adapters.authorization.module_03_adapter import Module03AuthorizationAdapter
from apps.resources.models import (
    Resource,
    ResourceContributor,
    ResourceMediaReference,
    ResourceRightsDeclaration,
    ResourceSubmission,
    ResourceTypeDefinition,
    ResourceVersion,
)
from apps.resources.services import PublicationService, ResourceService, SubmissionService


def require(req, permission):
    if not Module03AuthorizationAdapter().has_permission(req.user, permission, req):
        from rest_framework.exceptions import PermissionDenied

        raise PermissionDenied("Permission denied.")


class TypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceTypeDefinition
        fields = (
            "id",
            "code",
            "name",
            "description",
            "display_order",
            "supports_multiple_media",
            "supports_preview",
            "supports_series_structure",
        )


class ResourceSerializer(serializers.ModelSerializer):
    resource_type = TypeSerializer(read_only=True)

    class Meta:
        model = Resource
        fields = (
            "id",
            "public_id",
            "owner_type",
            "owner_id",
            "resource_type",
            "title",
            "slug",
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
            "lifecycle_status",
            "visibility_status",
            "first_published_at",
            "created_at",
            "updated_at",
        )


class PublicResourceSerializer(serializers.ModelSerializer):
    resource_type = TypeSerializer(read_only=True)

    class Meta:
        model = Resource
        fields = (
            "id",
            "public_id",
            "resource_type",
            "title",
            "slug",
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
            "first_published_at",
        )


class VersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceVersion
        fields = (
            "id",
            "resource",
            "version_number",
            "version_label",
            "title_snapshot",
            "metadata_snapshot",
            "taxonomy_snapshot",
            "pricing_snapshot",
            "change_notes",
            "version_status",
            "created_at",
            "submitted_at",
            "approved_at",
            "published_at",
            "locked_at",
        )


class SubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceSubmission
        fields = (
            "id",
            "resource",
            "resource_version",
            "submission_reference",
            "submission_status",
            "submitted_at",
            "last_status_sync_at",
            "created_at",
            "updated_at",
        )


class RightsDeclarationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceRightsDeclaration
        fields = (
            "id",
            "resource",
            "resource_version",
            "rights_type",
            "ownership_declaration",
            "licence_name",
            "licence_reference",
            "third_party_material_declared",
            "evidence_media_asset_id",
            "declared_at",
            "declaration_version",
            "status",
        )


class MediaReferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceMediaReference
        fields = (
            "id",
            "resource_version",
            "media_asset_id",
            "media_role",
            "display_order",
            "is_primary",
        )


class ContributorSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceContributor
        fields = (
            "id",
            "resource",
            "contributor_type",
            "contributor_id",
            "display_name_snapshot",
            "contribution_role",
            "display_order",
            "attribution_notes",
        )


def paginate(req, qs, ser):
    p = StandardResultsPagination()
    return p.get_paginated_response(ser(p.paginate_queryset(qs, req), many=True).data)


def published_qs():
    return Resource.objects.filter(
        lifecycle_status="published", visibility_status="public"
    ).select_related("resource_type")


class Base(APIView):
    pass


class ResourceTypesView(Base):
    serializer_class = TypeSerializer
    permission_classes = (AllowAny,)

    def get(self, req):
        return paginate(req, ResourceTypeDefinition.objects.filter(status="active"), TypeSerializer)


class CatalogueView(Base):
    serializer_class = PublicResourceSerializer
    permission_classes = (AllowAny,)

    def get(self, req):
        qs = published_qs()
        if q := req.query_params.get("q"):
            qs = qs.filter(
                Q(title__icontains=q)
                | Q(description__icontains=q)
                | Q(short_description__icontains=q)
            )
        for key, field in (
            ("resource_type", "resource_type__code"),
            ("category", "primary_category_id"),
            ("education_level", "education_level_id"),
            ("subject", "primary_subject_id"),
            ("curriculum_version", "curriculum_version_id"),
            ("language", "language_code"),
        ):
            if req.query_params.get(key):
                qs = qs.filter(**{field: req.query_params[key]})
        if mode := req.query_params.get("pricing_mode"):
            qs = qs.filter(pricing_mode=mode)
        if tag := req.query_params.get("tag"):
            qs = qs.filter(tag_assignments__tag_id=tag).distinct()
        ordering = req.query_params.get("ordering", "-first_published_at")
        allowed = {
            "-first_published_at",
            "first_published_at",
            "title",
            "-title",
            "proposed_price_amount",
            "-proposed_price_amount",
        }
        if ordering in allowed:
            qs = qs.order_by(ordering)
        return paginate(req, qs, PublicResourceSerializer)


class PublicResourceDetailView(Base):
    serializer_class = PublicResourceSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        resource = get_object_or_404(published_qs(), pk=pk)
        payload = PublicResourceSerializer(resource).data
        from apps.ratings_reviews.services.aggregation import RatingAggregationService

        payload["rating_summary"] = RatingAggregationService().public_data(resource.pk)
        return success_response(
            payload, request=req
        )


class PublicResourceSlugView(Base):
    serializer_class = PublicResourceSerializer
    permission_classes = (AllowAny,)

    def get(self, req, slug):
        resource = published_qs().filter(slug=slug).first()
        if not resource:
            from apps.resources.models import ResourceSlugHistory

            old = ResourceSlugHistory.objects.filter(old_slug=slug).first()
            if old:
                resource = published_qs().filter(pk=old.resource_id).first()
        if not resource:
            from django.http import Http404

            raise Http404
        payload = PublicResourceSerializer(resource).data
        from apps.ratings_reviews.services.aggregation import RatingAggregationService

        payload["rating_summary"] = RatingAggregationService().public_data(resource.pk)
        return success_response(payload, request=req)


class CreatorResourcesView(Base):
    serializer_class = ResourceSerializer

    def get(self, req):
        require(req, "resources.read_own")
        owned = [
            r
            for r in Resource.objects.filter(submitted_by_user=req.user).select_related(
                "resource_type"
            )
        ]
        return paginate(
            req,
            Resource.objects.filter(
                id__in=[x.id for x in owned if ResourceService().ownership.owns(req.user, x)]
            ),
            ResourceSerializer,
        )

    def post(self, req):
        require(req, "resources.create")
        return success_response(
            ResourceSerializer(ResourceService().create(req.user, req.data)).data,
            status_code=201,
            request=req,
        )


class CreatorResourceDetailView(Base):
    serializer_class = ResourceSerializer

    def obj(self, req, pk):
        r = get_object_or_404(Resource, pk=pk)
        ResourceService().require_owner(req.user, r)
        require(req, "resources.read_own")
        return r

    def get(self, req, pk):
        return success_response(ResourceSerializer(self.obj(req, pk)).data, request=req)

    def patch(self, req, pk):
        require(req, "resources.update_own")
        return success_response(
            ResourceSerializer(
                ResourceService().update_draft(req.user, self.obj(req, pk), req.data)
            ).data,
            request=req,
        )


class SaveDraftView(CreatorResourceDetailView):
    def post(self, req, pk):
        require(req, "resources.save_draft")
        return success_response(
            ResourceSerializer(
                ResourceService().update_draft(req.user, self.obj(req, pk), req.data)
            ).data,
            request=req,
        )


class ValidateResourceView(CreatorResourceDetailView):
    def post(self, req, pk):
        require(req, "resources.validate_own")
        return success_response(SubmissionService().validate_ready(self.obj(req, pk)), request=req)


class SubmitResourceView(CreatorResourceDetailView):
    def post(self, req, pk):
        require(req, "resources.submit_own")
        return success_response(
            SubmissionSerializer(
                SubmissionService().submit(
                    req.user,
                    self.obj(req, pk),
                    req.headers.get("Idempotency-Key") or req.data.get("idempotency_key"),
                )
            ).data,
            status_code=201,
            request=req,
        )


class CreateVersionView(CreatorResourceDetailView):
    serializer_class = VersionSerializer

    def post(self, req, pk):
        require(req, "resources.create_version_own")
        return success_response(
            VersionSerializer(ResourceService().create_revision(req.user, self.obj(req, pk))).data,
            status_code=201,
            request=req,
        )


class VersionsView(CreatorResourceDetailView):
    serializer_class = VersionSerializer

    def get(self, req, pk):
        return paginate(
            req, self.obj(req, pk).versions.order_by("-version_number"), VersionSerializer
        )


class SubmissionsView(CreatorResourceDetailView):
    serializer_class = SubmissionSerializer

    def get(self, req, pk):
        return paginate(
            req, self.obj(req, pk).submissions.order_by("-created_at"), SubmissionSerializer
        )


class ArchiveResourceView(CreatorResourceDetailView):
    def post(self, req, pk):
        require(req, "resources.archive_own")
        return success_response(
            ResourceSerializer(
                PublicationService().archive(
                    req.user, self.obj(req, pk), req.data.get("reason", "")
                )
            ).data,
            request=req,
        )


class DeclareRightsView(CreatorResourceDetailView):
    serializer_class = RightsDeclarationSerializer

    def post(self, req, pk):
        require(req, "resources.update_own")
        declaration = ResourceService().declare_rights(req.user, self.obj(req, pk), req.data)
        return success_response(
            RightsDeclarationSerializer(declaration).data, status_code=201, request=req
        )


class AttachMediaView(CreatorResourceDetailView):
    serializer_class = MediaReferenceSerializer

    def post(self, req, pk):
        require(req, "resources.update_own")
        ref = ResourceService().attach_media(
            req.user,
            self.obj(req, pk),
            req.data.get("media_asset_id"),
            req.data.get("media_role", "original_content"),
            bool(req.data.get("is_primary", False)),
        )
        return success_response(MediaReferenceSerializer(ref).data, status_code=201, request=req)


class AddContributorView(CreatorResourceDetailView):
    serializer_class = ContributorSerializer

    def post(self, req, pk):
        require(req, "resources.update_own")
        contributor = ResourceService().add_contributor(
            req.user,
            self.obj(req, pk),
            req.data.get("contributor_type"),
            req.data.get("contributor_id"),
            req.data.get("contribution_role", "author"),
            int(req.data.get("display_order", 0)),
            req.data.get("attribution_notes", ""),
        )
        return success_response(
            ContributorSerializer(contributor).data, status_code=201, request=req
        )


class AdminResourcesView(Base):
    serializer_class = ResourceSerializer

    def get(self, req):
        require(req, "resources.read_admin")
        return paginate(
            req,
            Resource.objects.select_related("resource_type").order_by("-created_at"),
            ResourceSerializer,
        )


class AdminResourceActionView(Base):
    serializer_class = ResourceSerializer

    def post(self, req, pk, action):
        r = get_object_or_404(Resource, pk=pk)
        if action == "suspend":
            require(req, "resources.suspend_admin")
            result = PublicationService().suspend(req.user, r, req.data.get("reason", ""))
        elif action == "archive":
            require(req, "resources.archive_admin")
            result = PublicationService().archive(req.user, r, req.data.get("reason", ""))
        elif action == "publish":
            require(req, "resources.manage_admin")
            result = PublicationService().publish(req.user, r)
        else:
            raise serializers.ValidationError("Unsupported action.")
        return success_response(ResourceSerializer(result).data, request=req)


class InternalModerationStatusView(Base):
    serializer_class = SubmissionSerializer
    permission_classes = (AllowAny,)

    def post(self, req):
        import hmac

        from django.conf import settings

        secret = getattr(
            settings,
            "RESOURCE_INTERNAL_SERVICE_TOKEN",
            getattr(settings, "NOTIFICATION_INTERNAL_SERVICE_TOKEN", ""),
        )
        if not secret or not hmac.compare_digest(secret, req.headers.get("X-Service-Token", "")):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Service authentication failed.")
        submission = get_object_or_404(
            ResourceSubmission, submission_reference=req.data.get("submission_reference")
        )
        SubmissionService().apply_moderation_status(
            submission, req.data.get("status"), callback_event_id=req.data.get("event_id")
        )
        return success_response(SubmissionSerializer(submission).data, request=req)
