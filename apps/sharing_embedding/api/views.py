from urllib.parse import urlsplit

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.utils.decorators import method_decorator
from django.views.decorators.clickjacking import xframe_options_exempt
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.common.exceptions import DomainError
from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.notifications.adapters.authorization.module_03_adapter import (
    Module03AuthorizationAdapter,
)
from apps.resources.models import Resource
from apps.sharing_embedding.api.serializers import (
    DomainCreateSerializer,
    EmbedAllowedDomainSerializer,
    EmbedConfigurationPatchSerializer,
    EmbedConfigurationSerializer,
    ShareConfigurationPatchSerializer,
    ShareConfigurationSerializer,
    SharingReasonSerializer,
)
from apps.sharing_embedding.integrations.resources import ShareResourceIntegration
from apps.sharing_embedding.models import (
    EmbedAllowedDomain,
    EmbedConfiguration,
    EmbedSecurityEvent,
    ShareConfiguration,
)
from apps.sharing_embedding.services.embed_code import EmbedCodeService
from apps.sharing_embedding.services.embedding import (
    EmbedConfigurationService,
    EmbedPolicyService,
)
from apps.sharing_embedding.services.runtime import EmbedRuntimeService
from apps.sharing_embedding.services.sharing import ShareConfigurationService


def require_permission(request, code):
    if not Module03AuthorizationAdapter().has_permission(request.user, code, request):
        raise PermissionDenied("Permission denied.")


def owned_resource(request, resource_id):
    resource = get_object_or_404(Resource, pk=resource_id)
    if not ShareResourceIntegration.creator_can_manage(request.user, resource):
        raise PermissionDenied("You are not authorized to manage this resource.")
    return resource


def request_origin(request):
    origin = request.headers.get("Origin", "").strip()
    if origin:
        return origin
    referer = request.headers.get("Referer", "").strip()
    if not referer:
        return ""
    parsed = urlsplit(referer)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return ""


class PublicShareView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "sharing_public"

    @extend_schema(operation_id="public_resource_share", responses=OpenApiTypes.OBJECT)
    def get(self, request, resource_id):
        data = ShareConfigurationService().public_data(resource_id)
        response = success_response(data, request=request)
        response["Cache-Control"] = "no-store"
        return response


class PublicSocialPreviewView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "sharing_public"

    @extend_schema(operation_id="public_resource_social_preview", responses=OpenApiTypes.OBJECT)
    def get(self, request, resource_id):
        data = ShareConfigurationService().social_metadata(resource_id)
        response = success_response(data, request=request)
        response["Cache-Control"] = "no-store"
        return response


class PublicShareSlugView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "sharing_public"

    @extend_schema(operation_id="resolve_public_share_slug", responses=OpenApiTypes.OBJECT)
    def get(self, request, slug):
        resource, metadata, legacy = ShareResourceIntegration().resolve_slug(slug)
        if resource is None or metadata is None:
            raise Http404
        data = ShareConfigurationService().public_data(resource.pk)
        data.update(
            {
                "requested_slug": slug,
                "legacy_slug": legacy,
                "redirect_required": slug != resource.slug,
            }
        )
        response = success_response(data, request=request)
        response["Cache-Control"] = "no-store"
        return response


class CreatorSharingView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "sharing_configuration"

    @extend_schema(operation_id="creator_get_sharing_configuration", responses=OpenApiTypes.OBJECT)
    def get(self, request, resource_id):
        require_permission(request, "sharing.resources.own.manage")
        owned_resource(request, resource_id)
        _, config, metadata, _ = ShareConfigurationService().get_or_create(
            resource_id, actor=request.user
        )
        canonical = (
            ShareConfigurationService().canonical_url(metadata["slug"])
            if metadata is not None
            else None
        )
        return success_response(
            {
                "configuration": ShareConfigurationSerializer(config).data,
                "canonical_url": canonical,
            },
            request=request,
        )

    @extend_schema(
        operation_id="creator_update_sharing_configuration",
        request=ShareConfigurationPatchSerializer,
        responses=ShareConfigurationSerializer,
    )
    def patch(self, request, resource_id):
        require_permission(request, "sharing.resources.own.manage")
        owned_resource(request, resource_id)
        serializer = ShareConfigurationPatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        config = ShareConfigurationService().update(
            resource_id=resource_id,
            actor=request.user,
            data=serializer.validated_data,
            reason=str(request.data.get("reason") or "")[:300],
        )
        return success_response(ShareConfigurationSerializer(config).data, request=request)


class CreatorCanonicalLinkView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="creator_canonical_share_link", responses=OpenApiTypes.OBJECT)
    def get(self, request, resource_id):
        require_permission(request, "sharing.resources.own.manage")
        owned_resource(request, resource_id)
        data = ShareConfigurationService().public_data(resource_id)
        return success_response(
            {"canonical_url": data["canonical_url"], "share_enabled": True},
            request=request,
        )


class CreatorEmbedView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "sharing_configuration"

    @extend_schema(
        operation_id="creator_get_embed_configuration",
        responses=EmbedConfigurationSerializer,
    )
    def get(self, request, resource_id):
        require_permission(request, "embedding.resources.own.manage")
        owned_resource(request, resource_id)
        config = EmbedConfigurationService().get_or_create(resource_id, actor=request.user)
        return success_response(EmbedConfigurationSerializer(config).data, request=request)

    @extend_schema(
        operation_id="creator_update_embed_configuration",
        request=EmbedConfigurationPatchSerializer,
        responses=EmbedConfigurationSerializer,
    )
    def patch(self, request, resource_id):
        require_permission(request, "embedding.resources.own.manage")
        owned_resource(request, resource_id)
        serializer = EmbedConfigurationPatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        config = EmbedConfigurationService().update(
            resource_id=resource_id,
            actor=request.user,
            data=serializer.validated_data,
            reason=str(request.data.get("reason") or "")[:300],
        )
        return success_response(EmbedConfigurationSerializer(config).data, request=request)


class CreatorEmbedCodeView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="creator_generate_embed_code",
        request=None,
        responses=OpenApiTypes.OBJECT,
    )
    def post(self, request, resource_id):
        require_permission(request, "embedding.resources.own.manage")
        resource, metadata = ShareResourceIntegration().public_resource(resource_id)
        if resource is None:
            raise Http404
        if not ShareResourceIntegration.creator_can_manage(request.user, resource):
            raise PermissionDenied("You are not authorized to manage this resource.")
        if metadata is None:
            raise DomainError("Resource is not publicly available.", code="RESOURCE_NOT_PUBLIC", status_code=409)
        return success_response(
            EmbedCodeService().generate(
                resource_id=resource_id,
                title=metadata["title"],
                request=request,
            ),
            request=request,
        )


class CreatorEmbedDomainListView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "sharing_configuration"

    def get_config(self, request, resource_id):
        require_permission(request, "embedding.resources.own.manage")
        resource = owned_resource(request, resource_id)
        return EmbedConfigurationService().get_or_create(
            resource.pk, actor=request.user
        )

    @extend_schema(
        operation_id="creator_list_embed_domains",
        responses=EmbedAllowedDomainSerializer(many=True),
    )
    def get(self, request, resource_id):
        config = self.get_config(request, resource_id)
        rows = config.allowed_domains.order_by("normalized_domain")
        return success_response(EmbedAllowedDomainSerializer(rows, many=True).data, request=request)

    @extend_schema(
        operation_id="creator_add_embed_domain",
        request=DomainCreateSerializer,
        responses=EmbedAllowedDomainSerializer,
    )
    def post(self, request, resource_id):
        config = self.get_config(request, resource_id)
        serializer = DomainCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            domain = EmbedConfigurationService().add_domain(
                config=config, actor=request.user, domain=serializer.validated_data["domain"]
            )
        except DjangoValidationError as exc:
            raise DomainError("Embed domain is invalid.", code="DOMAIN_INVALID") from exc
        return success_response(
            EmbedAllowedDomainSerializer(domain).data, status_code=201, request=request
        )


class CreatorEmbedDomainDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="creator_disable_embed_domain",
        request=None,
        responses=EmbedAllowedDomainSerializer,
    )
    def delete(self, request, resource_id, domain_id):
        require_permission(request, "embedding.resources.own.manage")
        resource = owned_resource(request, resource_id)
        config = EmbedConfigurationService().get_or_create(resource.pk, actor=request.user)
        domain = EmbedConfigurationService().disable_domain(
            config=config, domain_id=domain_id, actor=request.user
        )
        return success_response(EmbedAllowedDomainSerializer(domain).data, request=request)


class PublicEmbedConfigurationView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "sharing_public"

    @extend_schema(operation_id="public_embed_configuration", responses=OpenApiTypes.OBJECT)
    def get(self, request, resource_id):
        return success_response(
            EmbedRuntimeService().configuration(
                resource_id=resource_id,
                user=request.user if request.user.is_authenticated else None,
                origin=request_origin(request),
            ),
            request=request,
        )


class PublicEmbedFrameView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "sharing_public"

    @extend_schema(operation_id="public_embed_frame", responses=OpenApiTypes.STR)
    @method_decorator(xframe_options_exempt)
    def get(self, request, resource_id):
        origin = request_origin(request)
        decision = EmbedPolicyService().evaluate(
            resource_id=resource_id,
            user=request.user if request.user.is_authenticated else None,
            origin=origin,
        )
        if not decision["allowed"] or decision["embed_mode"] != "metadata_card":
            raise Http404
        metadata = ShareResourceIntegration().public_resource(resource_id)[1]
        canonical = ShareConfigurationService().canonical_url(metadata["slug"])
        response = render(
            request,
            "sharing_embedding/embed_card.html",
            {
                "title": metadata["title"],
                "description": metadata["description"],
                "creator": metadata["creator_display_name"],
                "canonical_url": canonical,
            },
        )
        config = EmbedConfiguration.objects.get(resource_id=resource_id)
        if config.embed_mode == "domain_restricted":
            ancestors = " ".join(
                f"https://{domain.normalized_domain}"
                for domain in config.allowed_domains.filter(status="active")
            )
            frame_ancestors = f"'self' {ancestors}" if ancestors else "'none'"
        else:
            frame_ancestors = "'self' https:"
        response["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'unsafe-inline'; img-src https:; "
            f"frame-ancestors {frame_ancestors}; base-uri 'none'; form-action 'none'"
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Referrer-Policy"] = "no-referrer"
        response["Cache-Control"] = "no-store"
        return response


class EmbedSessionView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "embed_session"

    @extend_schema(
        operation_id="create_embed_runtime_session",
        request=None,
        responses=OpenApiTypes.OBJECT,
    )
    def post(self, request, resource_id):
        require_permission(request, "embedding.sessions.own.manage")
        embed_session, reader_session, progress, page_count, delivery = (
            EmbedRuntimeService().start(
                resource_id=resource_id, user=request.user, origin=request_origin(request)
            )
        )
        return success_response(
            {
                "embed_session_id": str(embed_session.pk),
                "session_type": "reader",
                "module15_session_id": str(reader_session.pk),
                "page_count": page_count,
                "progress_version": progress.progress_version,
                "delivery": delivery,
                "expires_at": embed_session.expires_at,
            },
            status_code=201,
            request=request,
        )


class EmbedSessionDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="get_embed_runtime_session",
        request=None,
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request, session_id):
        require_permission(request, "embedding.sessions.own.manage")
        embed_session, reader_session, progress, delivery = EmbedRuntimeService().refresh(
            user=request.user, session_id=session_id, origin=request_origin(request)
        )
        return success_response(
            {
                "embed_session_id": str(embed_session.pk),
                "module15_session_id": str(reader_session.pk),
                "progress_version": progress.progress_version if progress else 0,
                "delivery": delivery,
                "expires_at": embed_session.expires_at,
            },
            request=request,
        )


class EmbedSessionRefreshView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "embed_session"

    @extend_schema(
        operation_id="refresh_embed_runtime_session",
        request=None,
        responses=OpenApiTypes.OBJECT,
    )
    def post(self, request, session_id):
        require_permission(request, "embedding.sessions.own.manage")
        embed_session, reader_session, progress, delivery = EmbedRuntimeService().refresh(
            user=request.user, session_id=session_id, origin=request_origin(request)
        )
        return success_response(
            {
                "embed_session_id": str(embed_session.pk),
                "module15_session_id": str(reader_session.pk),
                "progress_version": progress.progress_version if progress else 0,
                "delivery": delivery,
                "expires_at": embed_session.expires_at,
            },
            request=request,
        )


class EmbedSessionCloseView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="close_embed_runtime_session",
        request=None,
        responses=OpenApiTypes.OBJECT,
    )
    def post(self, request, session_id):
        require_permission(request, "embedding.sessions.own.manage")
        session = EmbedRuntimeService().close(user=request.user, session_id=session_id)
        return success_response(
            {"embed_session_id": str(session.pk), "status": session.status},
            request=request,
        )


class AdminShareConfigurationListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="admin_sharing_configurations", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        require_permission(request, "sharing.admin.read")
        rows = ShareConfiguration.objects.order_by("-updated_at")
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(ShareConfigurationSerializer(page, many=True).data)


class AdminEmbedConfigurationListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="admin_embedding_configurations", responses=OpenApiTypes.OBJECT
    )
    def get(self, request):
        require_permission(request, "embedding.admin.read")
        rows = EmbedConfiguration.objects.order_by("-updated_at")
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(EmbedConfigurationSerializer(page, many=True).data)


class AdminShareConfigurationDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="admin_sharing_configuration_detail",
        responses=ShareConfigurationSerializer,
    )
    def get(self, request, configuration_id):
        require_permission(request, "sharing.admin.read")
        config = get_object_or_404(ShareConfiguration, pk=configuration_id)
        return success_response(ShareConfigurationSerializer(config).data, request=request)


class AdminEmbedDomainListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="admin_embed_domains", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        require_permission(request, "embedding.admin.read")
        rows = EmbedAllowedDomain.objects.select_related("configuration").order_by(
            "-created_at"
        )
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(
            EmbedAllowedDomainSerializer(page, many=True).data
        )


class AdminShareActionView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        request=SharingReasonSerializer,
        operation_id="admin_share_restriction",
        responses=ShareConfigurationSerializer,
    )
    def post(self, request, resource_id, action):
        require_permission(request, "sharing.admin.enforce")
        serializer = SharingReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if action not in {"disable", "restore"}:
            raise DomainError("Action is invalid.", code="INVALID_ACTION")
        config = ShareConfigurationService().admin_set(
            resource_id=resource_id,
            actor=request.user,
            enabled=action == "restore",
            reason=serializer.validated_data["reason"],
        )
        return success_response(ShareConfigurationSerializer(config).data, request=request)


class AdminEmbedActionView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        request=SharingReasonSerializer,
        operation_id="admin_embed_restriction",
        responses=EmbedConfigurationSerializer,
    )
    def post(self, request, configuration_id, action):
        require_permission(request, "embedding.admin.manage")
        serializer = SharingReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        config = get_object_or_404(EmbedConfiguration, pk=configuration_id)
        if action not in {"disable", "restore"}:
            raise DomainError("Action is invalid.", code="INVALID_ACTION")
        result = EmbedConfigurationService().admin_set(
            resource_id=config.resource_id,
            actor=request.user,
            enabled=action == "restore",
            reason=serializer.validated_data["reason"],
        )
        return success_response(EmbedConfigurationSerializer(result).data, request=request)


class AdminEmbedSecurityEventsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="admin_embed_security_events", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        require_permission(request, "embedding.admin.read")
        rows = EmbedSecurityEvent.objects.order_by("-occurred_at")
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        data = [
            {
                "id": str(item.pk),
                "resource_id": str(item.resource_id),
                "event_type": item.event_type,
                "reason_code": item.reason_code,
                "origin_domain": item.origin_domain,
                "session_reference": str(item.session_reference)
                if item.session_reference
                else None,
                "occurred_at": item.occurred_at,
            }
            for item in page
        ]
        return paginator.get_paginated_response(data)
