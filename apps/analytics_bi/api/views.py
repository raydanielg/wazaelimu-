from datetime import date

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.access_control.services.authorization_service import AuthorizationService
from apps.analytics_bi.models import (
    TREND_METRICS,
    TREND_PERIODS,
    AnalyticsDataQualityException,
    KPIDailySnapshot,
    ReportRun,
    TrendingPolicy,
    TrendingSnapshotBatch,
)
from apps.analytics_bi.services.reporting import (
    REPORTS,
    AnalyticsReportingService,
)
from apps.analytics_bi.services.trending import TrendingService
from apps.common.responses.standard import success_response


def require(request, permission):
    if not AuthorizationService().has_permission(request.user, permission, context=request):
        raise PermissionDenied("Permission denied.")


class TrendingView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(responses=OpenApiTypes.OBJECT, tags=["Analytics & Trending"])
    def get(self, request):
        metric = request.query_params.get("metric", "most_purchased")
        period = request.query_params.get("period", "week")
        if metric not in dict(TREND_METRICS) or period not in dict(TREND_PERIODS):
            raise ValidationError("Unsupported metric or period.")
        raw_category = request.query_params.get("category_id")
        try:
            category_id = __import__("uuid").UUID(raw_category) if raw_category else None
        except (ValueError, TypeError):
            raise ValidationError({"category_id": "A valid category UUID is required."}) from None
        try:
            limit = int(request.query_params.get("page_size", "25"))
        except ValueError:
            raise ValidationError({"page_size": "Must be an integer."}) from None
        result = TrendingService().rankings(
            metric=metric,
            period=period,
            category_id=category_id,
            limit=min(max(limit, 1), 100),
        )
        return success_response(result, request=request)


class TrendingHistoryView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(responses=OpenApiTypes.OBJECT, tags=["Analytics & Trending"])
    def get(self, request, resource_id):
        from apps.moderation.models import TakedownCase
        from apps.resources.models import Resource

        resource = Resource.objects.filter(
            pk=resource_id,
            lifecycle_status="published",
            visibility_status="public",
            current_published_version__version_status="published",
        ).first()
        restricted = TakedownCase.objects.filter(
            resource_id=resource_id, restriction_status="restricted"
        ).exists()
        if not resource or restricted:
            return success_response([], request=request)
        batches = (
            TrendingSnapshotBatch.objects.filter(items__resource_id=resource_id, status="ready")
            .order_by("-generated_at")
            .distinct()[:100]
        )
        return success_response(
            [
                {
                    "metric": batch.metric,
                    "period": batch.period,
                    "category_id": str(batch.category_id) if batch.category_id else None,
                    "rank": batch.items.get(resource_id=resource_id).rank,
                    "snapshot_at": batch.generated_at,
                    "policy_version": batch.policy_version,
                }
                for batch in batches
            ],
            request=request,
        )


class AdminAnalyticsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=OpenApiTypes.OBJECT, tags=["Analytics & Reporting"])
    def get(self, request, report_key):
        require(
            request,
            "finance.ledger.view" if report_key == "finance" else "analytics.admin.view",
        )
        if report_key == "kpis":
            rows = KPIDailySnapshot.objects.order_by("-reporting_date", "kpi_key")[:200]
            data = [
                {
                    "key": row.kpi_key,
                    "date": row.reporting_date,
                    "value": str(row.value) if row.value is not None else None,
                    "unit": row.unit,
                    "status": row.status,
                    "reason": row.unavailable_reason,
                    "target": row.target_status,
                }
                for row in rows
            ]
        elif report_key == "data-quality":
            data = {
                "open_count": AnalyticsDataQualityException.objects.filter(
                    status__in=("new", "under_review")
                ).count(),
                "recent": list(
                    AnalyticsDataQualityException.objects.order_by("-last_seen_at").values(
                        "exception_type",
                        "safe_summary",
                        "status",
                        "occurrence_count",
                        "last_seen_at",
                    )[:50]
                ),
            }
        elif report_key == "finance":
            require(request, "finance.ledger.view")
            data = {"available": False, "reason": "FINANCE_LEDGER_NOT_IMPLEMENTED"}
        elif report_key in {"overview", "content", "engagement"}:
            service = AnalyticsReportingService()
            data = getattr(service, report_key)()
        else:
            raise ValidationError({"report_key": "Unknown predefined analytics view."})
        return success_response(data, request=request)


class CreatorAnalyticsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=OpenApiTypes.OBJECT, tags=["Creator Analytics"])
    def get(self, request):
        require(request, "content.analytics.view")
        return success_response(
            AnalyticsReportingService().creator_engagement(request.user), request=request
        )


class ReportCatalogView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=OpenApiTypes.OBJECT, tags=["Analytics & Reporting"])
    def get(self, request):
        require(request, "reporting.reports.run")
        return success_response(
            [
                {"report_key": key, "name": value[0], "category": value[1], "format": "json"}
                for key, value in REPORTS.items()
            ],
            request=request,
        )


class ReportRunView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT, tags=["Analytics & Reporting"]
    )
    def post(self, request, report_key):
        if report_key not in REPORTS:
            raise ValidationError({"report_key": "Unknown predefined report."})
        require(
            request,
            "finance.ledger.view" if report_key == "finance" else "reporting.reports.run",
        )
        raw = request.data or {}
        allowed = {"start_date", "end_date"}
        if set(raw) - allowed:
            raise ValidationError("Unsupported report parameters.")
        params = {}
        for key in ("start_date", "end_date"):
            if key in raw:
                try:
                    params[key] = date.fromisoformat(str(raw[key]))
                except ValueError:
                    raise ValidationError({key: "Use ISO date format."}) from None
        if (
            params.get("start_date")
            and params.get("end_date")
            and params["start_date"] > params["end_date"]
        ):
            raise ValidationError("Date range is invalid.")
        run = AnalyticsReportingService().run_report(
            key=report_key,
            actor=request.user,
            parameters=params,
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return success_response(
            {
                "run_id": str(run.pk),
                "status": run.status,
                "result": run.result,
                "result_digest": run.result_digest,
                "created_at": run.created_at,
            },
            request=request,
            status_code=201,
        )


class ReportRunDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=OpenApiTypes.OBJECT, tags=["Analytics & Reporting"])
    def get(self, request, run_id):
        run = ReportRun.objects.filter(pk=run_id).first()
        if run is None:
            raise ValidationError({"run_id": "Report run not found."})
        if run.report_key == "finance":
            require(request, "finance.ledger.view")
        else:
            require(request, "reporting.reports.run")
        if run.requested_by_id != request.user.pk and not AuthorizationService().has_permission(
            request.user, "analytics.admin.view", context=request
        ):
            raise PermissionDenied("Permission denied.")
        return success_response(
            {"run_id": str(run.pk), "status": run.status, "result": run.result}, request=request
        )


class TrendingConfigurationView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=OpenApiTypes.OBJECT, tags=["Analytics & Trending"])
    def get(self, request):
        require(request, "analytics.admin.view")
        return success_response(
            list(
                TrendingPolicy.objects.order_by("metric", "-version").values(
                    "metric",
                    "version",
                    "enabled",
                    "minimum_activity_count",
                    "effective_from",
                    "effective_until",
                    "approval_reference",
                )
            ),
            request=request,
        )

    @extend_schema(
        request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT, tags=["Analytics & Trending"]
    )
    def post(self, request):
        require(request, "analytics.trending.configure")
        data = request.data
        metric = data.get("metric")
        if metric not in dict(TREND_METRICS):
            raise ValidationError({"metric": "Unsupported ranking metric."})
        try:
            threshold = int(data.get("minimum_activity_count"))
        except (TypeError, ValueError):
            raise ValidationError(
                {"minimum_activity_count": "An approved integer threshold is required."}
            ) from None
        if threshold < 1 or len(str(data.get("approval_reference", "")).strip()) < 4:
            raise ValidationError("Provide a positive threshold and approval reference.")
        from django.db import transaction

        with transaction.atomic():
            current = TrendingPolicy.objects.select_for_update().filter(
                metric=metric, enabled=True, effective_until__isnull=True
            )
            version = (
                TrendingPolicy.objects.filter(metric=metric)
                .order_by("-version")
                .values_list("version", flat=True)
                .first()
                or 0
            ) + 1
            current.update(
                enabled=False,
                effective_until=__import__("django.utils.timezone", fromlist=["now"]).now(),
            )
            row = TrendingPolicy.objects.create(
                metric=metric,
                version=version,
                enabled=True,
                minimum_activity_count=threshold,
                created_by=request.user,
                approval_reference=str(data["approval_reference"])[:160],
            )
        return success_response(
            {"metric": row.metric, "version": row.version, "minimum_activity_count": threshold},
            request=request,
            status_code=201,
        )
