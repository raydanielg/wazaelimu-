from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.analytics_bi.models import TrendingPolicy
from apps.analytics_bi.services.aggregation import AnalyticsAggregationService
from apps.analytics_bi.services.ingestion import AnalyticsEventIngestionService
from apps.analytics_bi.services.reporting import KPIService
from apps.analytics_bi.services.trending import TrendingService
from apps.education_structure.models import ResourceCategory
from apps.resources.models import Resource


@shared_task(name="analytics_bi.poll_trusted_sources")
def poll_trusted_sources(limit=500):
    return AnalyticsEventIngestionService().poll_sources(limit=limit)


@shared_task(name="analytics_bi.aggregate_recent_days")
def aggregate_recent_days(days=3):
    return AnalyticsAggregationService().aggregate_recent_days(days=days)


@shared_task(name="analytics_bi.build_trending_snapshots")
def build_trending_snapshots():
    service = TrendingService()
    end_date = timezone.now()
    policies = TrendingPolicy.objects.filter(
        enabled=True, effective_from__lte=end_date, effective_until__isnull=True
    )
    categories = list(
        ResourceCategory.objects.filter(
            status="active",
            id__in=Resource.objects.filter(
                lifecycle_status="published", visibility_status="public"
            ).values_list("primary_category_id", flat=True),
        ).values_list("id", flat=True)[:100]
    )
    results = 0
    for policy in policies:
        for period in ("today", "week", "month", "year", "all_time"):
            for category_id in [None, *categories]:
                service.create_snapshot(
                    metric=policy.metric, period=period, category_id=category_id
                )
                results += 1
    return {"snapshots_created": results}


@shared_task(name="analytics_bi.calculate_daily_kpis")
def calculate_daily_kpis():
    return KPIService().calculate_day(timezone.localdate() - timedelta(days=1))
