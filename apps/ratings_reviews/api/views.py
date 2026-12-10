from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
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
from apps.ratings_reviews.api.serializers import (
    IntegrityResolutionSerializer,
    ModerationActionSerializer,
    ReviewAdminSerializer,
    ReviewCustomerSerializer,
    ReviewPublicSerializer,
    ReviewReportAdminSerializer,
    ReviewReportCreateSerializer,
    ReviewReportSerializer,
    ReviewSubmitSerializer,
    ReviewUpdateSerializer,
)
from apps.ratings_reviews.models import (
    RatingIntegrityEvent,
    RatingSummary,
    ResourceReview,
    ReviewReport,
)
from apps.ratings_reviews.services.aggregation import RatingAggregationService
from apps.ratings_reviews.services.reviews import ReviewService
from apps.resources.models import Resource
from apps.resources.services import ResourceService


def require(request, permission):
    if not Module03AuthorizationAdapter().has_permission(request.user, permission, request):
        raise PermissionDenied("Permission denied.")


def idempotency_key(request, data):
    return data.get("idempotency_key") or request.headers.get("Idempotency-Key", "")


def available_resource(resource_id):
    from apps.entitlements.integrations.resources import ResourceIntegration

    state = ResourceIntegration().availability(resource_id)
    if not state.get("exists") or not state.get("available"):
        raise DomainError("Resource is not available.", code="RESOURCE_NOT_AVAILABLE", status_code=404)
    return state


class PublicRatingSummaryView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "ratings_public"

    @extend_schema(operation_id="public_resource_rating_summary", responses=OpenApiTypes.OBJECT)
    def get(self, request, resource_id):
        available_resource(resource_id)
        return success_response(
            RatingAggregationService().public_data(resource_id), request=request
        )


class PublicReviewListView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "ratings_public"

    @extend_schema(operation_id="public_resource_reviews", responses=ReviewPublicSerializer(many=True))
    def get(self, request, resource_id):
        available_resource(resource_id)
        rows = ResourceReview.objects.filter(
            resource_id=resource_id,
            review_status="published",
            verification_status="verified",
            eligibility_record__status="valid",
        ).select_related("author__profile", "author__privacy_settings")
        rating = request.query_params.get("rating")
        if rating:
            try:
                rows = rows.filter(rating_value=int(rating))
            except ValueError as exc:
                raise DomainError("Rating filter is invalid.", code="FILTER_INVALID") from exc
        verified = request.query_params.get("verified")
        if verified in {"true", "false"}:
            rows = rows.filter(verification_status="verified" if verified == "true" else "not_verified")
        ordering = request.query_params.get("ordering", "-published_at")
        if ordering not in {"-published_at", "rating_high", "rating_low"}:
            raise DomainError("Review ordering is invalid.", code="ORDERING_INVALID")
        rows = rows.order_by(
            "-rating_value" if ordering == "rating_high" else
            "rating_value" if ordering == "rating_low" else "-published_at",
            "id",
        )
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(ReviewPublicSerializer(page, many=True).data)


class PublicReviewDetailView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "ratings_public"

    @extend_schema(operation_id="public_review_detail", responses=ReviewPublicSerializer)
    def get(self, request, resource_id, review_id):
        available_resource(resource_id)
        review = get_object_or_404(
            ResourceReview.objects.select_related(
                "author__profile", "author__privacy_settings"
            ),
            pk=review_id,
            resource_id=resource_id,
            review_status="published",
            verification_status="verified",
            eligibility_record__status="valid",
        )
        return success_response(ReviewPublicSerializer(review).data, request=request)


class CustomerReviewCreateView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "review_submit"

    @extend_schema(
        operation_id="customer_submit_resource_review",
        request=ReviewSubmitSerializer,
        responses=ReviewCustomerSerializer,
    )
    def post(self, request, resource_id):
        require(request, "ratings.ratings.create")
        require(request, "reviews.reviews.manage_own")
        serializer = ReviewSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        key = idempotency_key(request, data)
        if not key:
            raise DomainError("A valid idempotency key is required.", code="IDEMPOTENCY_KEY_REQUIRED")
        review, replay = ReviewService().submit(
            user=request.user,
            resource_id=resource_id,
            rating=data["rating_value"],
            title=data.get("review_title", ""),
            body=data.get("review_body", ""),
            idempotency_key=key,
            correlation_id=getattr(request, "correlation_id", "") or "",
        )
        return success_response(
            ReviewCustomerSerializer(review).data,
            status_code=200 if replay else 201,
            request=request,
        )


class CustomerReviewListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="customer_reviews", responses=ReviewCustomerSerializer(many=True))
    def get(self, request):
        require(request, "reviews.reviews.manage_own")
        rows = ResourceReview.objects.filter(author=request.user).order_by("-created_at")
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(ReviewCustomerSerializer(page, many=True).data)


class CustomerReviewDetailView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "review_submit"

    @extend_schema(operation_id="customer_review_detail", responses=ReviewCustomerSerializer)
    def get(self, request, review_id):
        require(request, "reviews.reviews.manage_own")
        review = get_object_or_404(ResourceReview, pk=review_id, author=request.user)
        return success_response(ReviewCustomerSerializer(review).data, request=request)

    @extend_schema(
        operation_id="customer_update_review",
        request=ReviewUpdateSerializer,
        responses=ReviewCustomerSerializer,
    )
    def patch(self, request, review_id):
        require(request, "reviews.reviews.manage_own")
        serializer = ReviewUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        key = idempotency_key(request, data)
        if not key:
            raise DomainError("A valid idempotency key is required.", code="IDEMPOTENCY_KEY_REQUIRED")
        review, _ = ReviewService().update(
            user=request.user,
            review_id=review_id,
            data=data,
            idempotency_key=key,
            reason=data.get("reason", ""),
            correlation_id=getattr(request, "correlation_id", "") or "",
        )
        return success_response(ReviewCustomerSerializer(review).data, request=request)

    @extend_schema(operation_id="customer_remove_review", request=None, responses=ReviewCustomerSerializer)
    def delete(self, request, review_id):
        require(request, "reviews.reviews.manage_own")
        review = ReviewService().remove(
            user=request.user,
            review_id=review_id,
            correlation_id=getattr(request, "correlation_id", "") or "",
        )
        return success_response(ReviewCustomerSerializer(review).data, request=request)


class ReviewReportView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "review_submit"

    @extend_schema(operation_id="report_review", request=ReviewReportCreateSerializer, responses=ReviewReportSerializer)
    def post(self, request, review_id):
        require(request, "reviews.reports.create")
        serializer = ReviewReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report, created = ReviewService().report(
            reporter=request.user,
            review_id=review_id,
            reason=serializer.validated_data["report_reason"],
            details=serializer.validated_data.get("additional_details", ""),
            correlation_id=getattr(request, "correlation_id", "") or "",
        )
        return success_response(
            ReviewReportSerializer(report).data, status_code=201 if created else 200, request=request
        )


class CustomerReportListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="customer_review_reports", responses=ReviewReportSerializer(many=True))
    def get(self, request):
        require(request, "reviews.reports.create")
        rows = ReviewReport.objects.filter(reporter=request.user).order_by("-created_at")
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(ReviewReportSerializer(page, many=True).data)


class CreatorFeedbackView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="creator_resource_reviews", responses=ReviewPublicSerializer(many=True))
    def get(self, request, resource_id):
        require(request, "reviews.creator.read")
        resource = get_object_or_404(Resource, pk=resource_id)
        if not ResourceService().ownership.owns(request.user, resource):
            raise PermissionDenied("You are not authorized to view this feedback.")
        rows = ResourceReview.objects.filter(
            resource_id=resource_id,
            review_status="published",
            verification_status="verified",
            eligibility_record__status="valid",
        ).select_related("author__profile", "author__privacy_settings").order_by("-published_at")
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(ReviewPublicSerializer(page, many=True).data)


class CreatorRatingSummaryView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="creator_resource_rating_summary", responses=OpenApiTypes.OBJECT)
    def get(self, request, resource_id):
        require(request, "reviews.creator.read")
        resource = get_object_or_404(Resource, pk=resource_id)
        if not ResourceService().ownership.owns(request.user, resource):
            raise PermissionDenied("You are not authorized to view this feedback.")
        return success_response(
            RatingAggregationService().public_data(resource_id), request=request
        )


class AdminReviewListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="admin_reviews", responses=ReviewAdminSerializer(many=True))
    def get(self, request):
        require(request, "reviews.admin.read")
        rows = ResourceReview.objects.all().order_by("-created_at")
        status = request.query_params.get("status")
        if status:
            rows = rows.filter(review_status=status)
        if request.query_params.get("flagged") == "true":
            rows = rows.exclude(risk_level="normal")
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(ReviewAdminSerializer(page, many=True).data)


class AdminReviewDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="admin_review_detail", responses=ReviewAdminSerializer)
    def get(self, request, review_id):
        require(request, "reviews.admin.read")
        review = get_object_or_404(ResourceReview, pk=review_id)
        return success_response(ReviewAdminSerializer(review).data, request=request)


class AdminFlaggedReviewListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="admin_flagged_reviews", responses=ReviewAdminSerializer(many=True))
    def get(self, request):
        require(request, "reviews.admin.read")
        rows = ResourceReview.objects.exclude(risk_level="normal").order_by("-created_at")
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(ReviewAdminSerializer(page, many=True).data)


class AdminReviewReportListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="admin_review_reports",
        responses=ReviewReportAdminSerializer(many=True),
    )
    def get(self, request):
        require(request, "reviews.admin.read")
        rows = ReviewReport.objects.select_related("review").order_by("-created_at")
        if request.query_params.get("status"):
            rows = rows.filter(status=request.query_params["status"])
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response(
            ReviewReportAdminSerializer(page, many=True).data
        )


class AdminReviewModerateView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="admin_moderate_review",
        request=ModerationActionSerializer,
        responses=ReviewAdminSerializer,
    )
    def post(self, request, review_id):
        require(request, "reviews.admin.moderate")
        serializer = ModerationActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        review = ReviewService().moderate(
            review_id=review_id,
            actor=request.user,
            action=data["action"],
            reason_code=data["reason_code"],
            reason=data["reason"],
            correlation_id=getattr(request, "correlation_id", "") or "",
        )
        return success_response(ReviewAdminSerializer(review).data, request=request)


class AdminIntegrityListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="admin_rating_integrity_events", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        require(request, "ratings.admin.integrity")
        rows = RatingIntegrityEvent.objects.select_related("review").order_by("-detected_at")
        status = request.query_params.get("status", "open")
        rows = rows.filter(status=status)
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        data = [
            {
                "id": str(event.pk),
                "review_id": str(event.review_id),
                "resource_id": str(event.review.resource_id),
                "risk_level": event.risk_level,
                "reason_codes": event.reason_codes,
                "status": event.status,
                "detected_at": event.detected_at,
            }
            for event in page
        ]
        return paginator.get_paginated_response(data)


class AdminIntegrityResolveView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="admin_resolve_integrity_event",
        request=IntegrityResolutionSerializer,
        responses=OpenApiTypes.OBJECT,
    )
    def post(self, request, event_id):
        require(request, "ratings.admin.integrity")
        serializer = IntegrityResolutionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event = get_object_or_404(RatingIntegrityEvent, pk=event_id)
        event.status = serializer.validated_data["status"]
        event.resolution_reason = serializer.validated_data["reason"].strip()
        event.reviewed_by = request.user
        event.resolved_at = timezone.now()
        event.save()
        from apps.ratings_reviews.integrations.moderation import ReviewModerationIntegration
        from apps.ratings_reviews.services.events import record_rating_event

        correlation_id = getattr(request, "correlation_id", "") or ""
        record_rating_event(
            key=f"rating.integrity.resolved:{event.pk}:{event.status}",
            event_type="rating.integrity_resolved",
            review=event.review,
            actor=request.user,
            metadata={"status": event.status},
            correlation_id=correlation_id,
        )
        ReviewModerationIntegration().record(
            event_type="rating.integrity_resolved",
            review=event.review,
            actor=request.user,
            reason_code=event.status,
            reason=event.resolution_reason,
            correlation_id=correlation_id,
        )
        return success_response(
            {"event_id": str(event.pk), "status": event.status}, request=request
        )


class AdminRatingSummaryRebuildView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="admin_rebuild_rating_summary", request=None, responses=OpenApiTypes.OBJECT)
    def post(self, request, resource_id):
        require(request, "ratings.admin.reconcile")
        summary = RatingAggregationService().recalculate(
            resource_id, correlation_id=getattr(request, "correlation_id", "") or ""
        )
        from apps.core.models import ConfigurationAuditEvent

        ConfigurationAuditEvent.objects.create(
            actor=request.user,
            action="ratings.summary.rebuilt",
            object_type="rating_summary",
            object_id=str(resource_id),
            correlation_id=getattr(request, "correlation_id", "") or "",
            safe_metadata={"projection_version": summary.projection_version},
        )
        return success_response(
            RatingAggregationService().public_data(resource_id), request=request
        )


class AdminRatingReconciliationView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="admin_rating_summary_reconciliation",
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request):
        require(request, "ratings.admin.reconcile")
        resource_ids = set(ResourceReview.objects.values_list("resource_id", flat=True))
        resource_ids.update(RatingSummary.objects.values_list("resource_id", flat=True))
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(sorted(resource_ids, key=str), request, view=self)
        results = []
        for resource_id in page:
            rows = ResourceReview.objects.filter(
                resource_id=resource_id,
                review_status="published",
                verification_status="verified",
                eligibility_record__status="valid",
            )
            expected = rows.aggregate(
                average=Avg("rating_value"),
                count=Count("id"),
                verified=Count("id", filter=Q(verification_status="verified")),
            )
            stored = RatingAggregationService().public_data(resource_id)
            average = f'{(expected["average"] or 0):.2f}'
            results.append(
                {
                    "resource_id": str(resource_id),
                    "matches": (
                        stored["total_ratings"] == expected["count"]
                        and stored["verified_ratings"] == expected["verified"]
                        and stored["average_rating"] == average
                    ),
                    "stored_total": stored["total_ratings"],
                    "expected_total": expected["count"],
                    "stored_average": stored["average_rating"],
                    "expected_average": average,
                }
            )
        return paginator.get_paginated_response(results)
