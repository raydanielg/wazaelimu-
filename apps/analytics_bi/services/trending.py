from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import F, Sum
from django.utils import timezone

from apps.analytics_bi.models import (
    ResourceMetricDaily,
    TrendingPolicy,
    TrendingSnapshotBatch,
    TrendingSnapshotItem,
)
from apps.education_structure.models import ResourceCategory
from apps.moderation.models import TakedownCase
from apps.ratings_reviews.models import RatingSummary
from apps.resources.models import Resource

FIELDS = {
    "most_purchased": "purchase_count",
    "most_read": "reader_session_count",
    "most_engaged": "engagement_count",
    "most_completed": "completion_count",
}


def period_bounds(period, *, now=None):
    now = now or timezone.now()
    zone = ZoneInfo(settings.TIME_ZONE)
    local_now = now.astimezone(zone)
    day = local_now.date()
    if period == "today":
        start = datetime.combine(day, time.min, tzinfo=zone)
    elif period == "week":
        start = datetime.combine(day - timedelta(days=day.weekday()), time.min, tzinfo=zone)
    elif period == "month":
        start = datetime.combine(day.replace(day=1), time.min, tzinfo=zone)
    elif period == "year":
        start = datetime.combine(day.replace(month=1, day=1), time.min, tzinfo=zone)
    elif period == "all_time":
        start = None
    else:
        raise ValueError("Unsupported trending period.")
    return start.astimezone(UTC) if start else None, now


class TrendingService:
    def active_policy(self, metric, *, at=None):
        at = at or timezone.now()
        return (
            TrendingPolicy.objects.filter(
                metric=metric,
                enabled=True,
                effective_from__lte=at,
                effective_until__isnull=True,
            )
            .order_by("-version")
            .first()
        )

    def create_snapshot(self, *, metric, period, category_id=None, limit=100):
        if metric not in dict(TrendingPolicy._meta.get_field("metric").choices):
            raise ValueError("Unsupported trending metric.")
        start, end = period_bounds(period)
        policy = self.active_policy(metric)
        batch = TrendingSnapshotBatch.objects.create(
            category_id=category_id,
            metric=metric,
            period=period,
            period_start=start,
            period_end=end,
            policy_version=policy.version if policy else 0,
            status="insufficient_data",
            reason_code="RANKING_POLICY_NOT_CONFIGURED" if not policy else "",
        )
        if not policy or metric in {"most_viewed", "most_downloaded"}:
            if policy and metric in {"most_viewed", "most_downloaded"}:
                batch.reason_code = "SOURCE_NOT_IMPLEMENTED"
                batch.save(update_fields=("reason_code",))
            return batch
        if metric == "top_rated" and period != "all_time":
            batch.reason_code = "RATING_HISTORY_NOT_AVAILABLE_FOR_PERIOD"
            batch.save(update_fields=("reason_code",))
            return batch
        if (
            category_id
            and not ResourceCategory.objects.filter(pk=category_id, status="active").exists()
        ):
            batch.reason_code = "CATEGORY_INACTIVE_OR_UNKNOWN"
            batch.save(update_fields=("reason_code",))
            return batch

        if metric == "top_rated":
            ranked = list(
                RatingSummary.objects.filter(
                    total_eligible_ratings__gte=policy.minimum_activity_count
                )
                .order_by("-average_rating", "-total_eligible_ratings", "resource_id")
                .values("resource_id", "average_rating", "total_eligible_ratings")[:limit]
            )
            ranked = self._filter_public(ranked, category_id)
            values = [
                (row["resource_id"], Decimal(row["average_rating"]), row["total_eligible_ratings"])
                for row in ranked
            ]
        else:
            metric_field = FIELDS.get(metric)
            if not metric_field:
                batch.reason_code = "METRIC_SOURCE_NOT_IMPLEMENTED"
                batch.save(update_fields=("reason_code",))
                return batch
            daily = ResourceMetricDaily.objects.all()
            if start:
                start_day = start.astimezone(ZoneInfo(settings.TIME_ZONE)).date()
                daily = daily.filter(reporting_date__gte=start_day)
            end_day = end.astimezone(ZoneInfo(settings.TIME_ZONE)).date()
            daily = daily.filter(reporting_date__lte=end_day)
            if category_id:
                daily = daily.filter(category_id=category_id)
            if metric == "most_engaged":
                daily = daily.annotate(
                    engagement_count=F("reader_session_count") + F("ebook_progress_count")
                )
            ranked = list(
                daily.values("resource_id")
                .annotate(value=Sum(metric_field))
                .filter(value__gte=policy.minimum_activity_count)
                .order_by("-value", "resource_id")[:limit]
            )
            ranked = self._filter_public(ranked, category_id)
            values = [(row["resource_id"], Decimal(row["value"]), row["value"]) for row in ranked]

        if not values:
            batch.reason_code = "INSUFFICIENT_ACTIVITY"
            batch.save(update_fields=("reason_code",))
            return batch
        TrendingSnapshotItem.objects.bulk_create(
            [
                TrendingSnapshotItem(
                    batch=batch,
                    resource_id=resource_id,
                    rank=position,
                    metric_value=value,
                    supporting_signals={"qualified_activity_count": int(activity)},
                )
                for position, (resource_id, value, activity) in enumerate(values, start=1)
            ]
        )
        batch.status = "ready"
        batch.item_count = len(values)
        batch.save(update_fields=("status", "item_count"))
        return batch

    @staticmethod
    def _filter_public(rows, category_id):
        resource_ids = [row["resource_id"] for row in rows]
        public = Resource.objects.filter(
            id__in=resource_ids,
            lifecycle_status="published",
            visibility_status="public",
            current_published_version__version_status="published",
        )
        if category_id:
            public = public.filter(primary_category_id=category_id)
        restricted_ids = TakedownCase.objects.filter(restriction_status="restricted").values_list(
            "resource_id", flat=True
        )
        ids = set(public.exclude(id__in=restricted_ids).values_list("id", flat=True))
        return [row for row in rows if row["resource_id"] in ids]

    def rankings(self, *, metric, period, category_id=None, limit=50):
        policy = self.active_policy(metric)
        if policy is None:
            return {
                "available": False,
                "metric": metric,
                "period": period,
                "category_id": str(category_id) if category_id else None,
                "snapshot_at": None,
                "reason": "RANKING_POLICY_NOT_CONFIGURED",
                "results": [],
            }
        batch = (
            TrendingSnapshotBatch.objects.filter(
                metric=metric,
                period=period,
                category_id=category_id,
                policy_version=policy.version,
            )
            .order_by("-generated_at")
            .first()
        )
        if batch is None or batch.status != "ready":
            return {
                "available": False,
                "metric": metric,
                "period": period,
                "category_id": str(category_id) if category_id else None,
                "snapshot_at": batch.generated_at if batch else None,
                "reason": batch.reason_code if batch else "SNAPSHOT_NOT_AVAILABLE",
                "results": [],
            }
        items = batch.items.order_by("rank")[: min(max(1, limit), 100)]
        resources = {
            row.pk: row
            for row in Resource.objects.filter(
                pk__in=[item.resource_id for item in items],
                lifecycle_status="published",
                visibility_status="public",
                current_published_version__version_status="published",
            ).select_related("resource_type")
        }
        restricted_ids = set(
            TakedownCase.objects.filter(
                restriction_status="restricted",
                resource_id__in=resources.keys(),
            ).values_list("resource_id", flat=True)
        )
        results = []
        for item in items:
            resource = resources.get(item.resource_id)
            if not resource or resource.pk in restricted_ids:
                continue
            results.append(
                {
                    "resource_id": str(resource.pk),
                    "public_id": resource.public_id,
                    "slug": resource.slug,
                    "title": resource.current_published_version.title_snapshot,
                    "resource_type": resource.resource_type.code,
                    "rank": item.rank,
                    "metric_value": str(item.metric_value),
                }
            )
        return {
            "available": True,
            "metric": batch.metric,
            "period": batch.period,
            "category_id": str(batch.category_id) if batch.category_id else None,
            "snapshot_at": batch.generated_at,
            "policy_version": batch.policy_version,
            "results": results,
        }
