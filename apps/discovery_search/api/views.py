import uuid

from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.access_control.services.authorization_service import AuthorizationService
from apps.analytics_bi.models import TREND_METRICS, TREND_PERIODS, TrendingPolicy
from apps.analytics_bi.services.trending import TrendingService
from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.discovery_search.api.serializers import (
    DiscoveryEnvelopeSerializer,
    DiscoveryPreferenceSerializer,
    SearchResultSerializer,
)
from apps.discovery_search.models import ResourceSearchDocument, SearchIndexEventReceipt
from apps.discovery_search.services.discovery import (
    DiscoveryFeedService,
    RelatedResourceService,
    ResourceRecommendationService,
    document_summary,
)
from apps.discovery_search.services.indexing import SearchIndexService
from apps.discovery_search.services.search import PostgreSQLSearchProvider
from apps.resources.models import ResourceEvent
from apps.users.models import CustomerProfile
from apps.users.services.profile_service import CustomerProfileService

ALLOWED_SEARCH_PARAMS = {
    "q",
    "resource_type",
    "category_id",
    "subject_id",
    "education_level_id",
    "grade_id",
    "curriculum_id",
    "tag_id",
    "language",
    "creator_id",
    "is_free",
    "min_price",
    "max_price",
    "currency",
    "minimum_rating",
    "sort",
    "page",
    "page_size",
}


def require(request, permission):
    if not AuthorizationService().has_permission(request.user, permission, context=request):
        raise PermissionDenied("Permission denied.")


class DiscoveryPagination(StandardResultsPagination):
    page_size = 20
    max_page_size = 50


@extend_schema(tags=["Discovery"])
class SearchView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "discovery_search"
    serializer_class = SearchResultSerializer

    def get(self, request):
        unknown = set(request.query_params) - ALLOWED_SEARCH_PARAMS
        if unknown:
            raise ValidationError({"query": "Unsupported search parameter."})
        params = {
            key: request.query_params.get(key)
            for key in ALLOWED_SEARCH_PARAMS
            if key in request.query_params
        }
        provider = PostgreSQLSearchProvider()
        queryset, normalized, sort = provider.search(query=params.pop("q", ""), params=params)
        paginator = DiscoveryPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        results = [document_summary(row) for row in page]
        response = paginator.get_paginated_response(results)
        response.data["data"] = {
            "query": request.query_params.get("q", ""),
            "normalized_query": normalized,
            "sort": sort,
            "applied_filters": {
                key: value
                for key, value in params.items()
                if key not in {"page", "page_size", "sort"} and value not in (None, "")
            },
            "results": response.data["data"],
        }
        return response


@extend_schema(tags=["Discovery"])
class SearchSuggestionView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "discovery_suggestions"
    serializer_class = DiscoveryEnvelopeSerializer

    def get(self, request):
        suggestions = PostgreSQLSearchProvider().suggestions(request.query_params.get("q", ""))
        return success_response({"suggestions": suggestions}, request=request)


@extend_schema(tags=["Discovery"])
class SearchFacetsView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "discovery_search"
    serializer_class = DiscoveryEnvelopeSerializer

    def get(self, request):
        return success_response(PostgreSQLSearchProvider().facets(), request=request)


@extend_schema(tags=["Discovery"])
class HomeDiscoveryView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = DiscoveryEnvelopeSerializer

    def get(self, request):
        return success_response(
            DiscoveryFeedService().home(
                user=request.user if request.user.is_authenticated else None,
                request=request,
            ),
            request=request,
        )


@extend_schema(tags=["Discovery"])
class NewReleasesView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = DiscoveryEnvelopeSerializer

    def get(self, request):
        queryset = (
            PostgreSQLSearchProvider()
            .base_queryset()
            .order_by("-first_published_at", "resource_id")
        )
        paginator = DiscoveryPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        response = paginator.get_paginated_response(
            [
                document_summary(
                    item,
                    source="new_release",
                    reason_code="RECENTLY_PUBLISHED",
                    reason_label="Recently published",
                )
                for item in page
            ]
        )
        return response


@extend_schema(tags=["Discovery"])
class RecommendationsView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = DiscoveryEnvelopeSerializer

    def get(self, request):
        rows = ResourceRecommendationService().for_user(
            request.user if request.user.is_authenticated else None
        )
        profile = (
            CustomerProfile.objects.filter(
                user=request.user,
                customer_status="active",
                allow_personalized_recommendations=True,
            ).exists()
            if request.user.is_authenticated
            else False
        )
        return success_response(
            {
                "personalization_enabled": profile,
                "results": [
                    document_summary(
                        document,
                        source=source,
                        reason_code=(
                            "SELECTED_PREFERENCES"
                            if source == "selected_preferences"
                            else "RECENTLY_PUBLISHED"
                        ),
                        reason_label=label,
                    )
                    for document, source, label in rows
                ],
            },
            request=request,
        )


@extend_schema(tags=["Discovery"])
class RelatedResourcesView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = DiscoveryEnvelopeSerializer

    def get(self, request, resource_id):
        rows = RelatedResourceService().related(resource_id)
        return success_response(
            {
                "results": [
                    document_summary(
                        row,
                        source="related_resource",
                        reason_code="SHARED_EDUCATIONAL_METADATA",
                        reason_label="Related to this resource",
                    )
                    for row in rows
                ]
            },
            request=request,
        )


@extend_schema(tags=["Discovery"])
class TaxonomyResourcesView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = DiscoveryEnvelopeSerializer

    def get(self, request, taxonomy_id, taxonomy_type):
        params = {"subject_id" if taxonomy_type == "subject" else "category_id": str(taxonomy_id)}
        queryset, _, _ = PostgreSQLSearchProvider().search(params=params)
        paginator = DiscoveryPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response([document_summary(row) for row in page])


@extend_schema(tags=["Discovery"])
class UnavailableRankingView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = DiscoveryEnvelopeSerializer

    def get(self, request):
        return success_response(
            {
                "available": False,
                "results": [],
                "reason": "AUTHORITATIVE_TRENDING_PROVIDER_NOT_IMPLEMENTED",
            },
            request=request,
        )


class TrendingDiscoveryView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = DiscoveryEnvelopeSerializer

    def get(self, request):
        metric = request.query_params.get("metric", "most_purchased")
        period = request.query_params.get("period", "week")
        if metric not in dict(TREND_METRICS) or period not in dict(TREND_PERIODS):
            raise ValidationError("Unsupported metric or period.")
        raw_category = request.query_params.get("category_id")
        try:
            category_id = uuid.UUID(raw_category) if raw_category else None
        except (ValueError, TypeError):
            raise ValidationError({"category_id": "A valid category UUID is required."}) from None
        result = TrendingService().rankings(
            metric=metric,
            period=period,
            category_id=category_id,
            limit=100,
        )
        return success_response(result, request=request)


@extend_schema(tags=["Discovery Preferences"])
class MyDiscoveryPreferencesView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = DiscoveryPreferenceSerializer

    def get(self, request):
        require(request, "users.profile.manage_customer_profile")
        profile = CustomerProfile.objects.filter(user=request.user).first()
        if not profile:
            profile, _ = CustomerProfileService().initialize(request.user)
        return success_response(DiscoveryPreferenceSerializer(profile).data, request=request)

    def patch(self, request):
        require(request, "users.profile.manage_customer_profile")
        serializer = DiscoveryPreferenceSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        profile = CustomerProfileService().update(request.user, serializer.validated_data)
        return success_response(DiscoveryPreferenceSerializer(profile).data, request=request)


@extend_schema(tags=["Discovery Operations"])
class SearchIndexStatusView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = DiscoveryEnvelopeSerializer

    def get(self, request):
        require(request, "discovery.admin.read")
        public_count = PostgreSQLSearchProvider().base_queryset().count()
        return success_response(
            {
                "provider": "postgresql_full_text",
                "indexed_public_documents": public_count,
                "resource_events_received": SearchIndexEventReceipt.objects.count(),
                "trending_provider_available": TrendingPolicy.objects.filter(
                    enabled=True, effective_until__isnull=True
                ).exists(),
                "last_indexed_at": ResourceSearchDocument.objects.order_by("-indexed_at")
                .values_list("indexed_at", flat=True)
                .first(),
            },
            request=request,
        )


@extend_schema(tags=["Discovery Operations"])
class SearchIndexRebuildView(APIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = DiscoveryEnvelopeSerializer

    def post(self, request):
        require(request, "discovery.admin.index.rebuild")
        dry_run = request.data.get("dry_run", True)
        if not isinstance(dry_run, bool):
            raise ValidationError({"dry_run": "Expected a boolean."})
        if dry_run:
            count = ResourceEvent.objects.filter(
                event_type__in=(
                    "resource.published",
                    "resource.suspended",
                    "resource.archived",
                    "resource.restored_from_moderation",
                )
            ).count()
            return success_response(
                {"dry_run": True, "resource_events_available": count},
                request=request,
            )
        return success_response(
            {"dry_run": False, **SearchIndexService().rebuild()},
            request=request,
        )
