from datetime import date, datetime, timezone
from uuid import uuid4

import pytest

from apps.analytics_bi.models import (
    AnalyticsEvent,
    ResourceMetricDaily,
    TrendingPolicy,
)
from apps.analytics_bi.services.aggregation import AnalyticsAggregationService
from apps.analytics_bi.services.trending import TrendingService, period_bounds


def test_period_bounds_use_monday_week_start(settings):
    settings.TIME_ZONE = "Africa/Dar_es_Salaam"
    now = datetime(2026, 6, 10, 9, 30, tzinfo=timezone.utc)  # Wednesday, EAT noon
    start, end = period_bounds("week", now=now)
    assert start == datetime(2026, 6, 7, 21, 0, tzinfo=timezone.utc)
    assert end == now
    assert period_bounds("all_time", now=now) == (None, now)


@pytest.mark.django_db
def test_daily_aggregation_rebuild_is_idempotent():
    day = date(2026, 6, 10)
    resource_id = uuid4()
    dimensions = {
        "source_module": "reader_player",
        "source_event_id": uuid4(),
        "source_line_reference": "",
        "resource_id": resource_id,
        "creator_reference": None,
        "category_id": None,
        "resource_type_code": "ebook",
        "occurred_at": datetime(2026, 6, 10, 8, tzinfo=timezone.utc),
        "reporting_date": day,
        "payload_digest": "a" * 64,
    }
    AnalyticsEvent.objects.create(event_type="reader.session_started", **dimensions)
    AnalyticsEvent.objects.create(
        event_type="ebook.progress_updated",
        **{**dimensions, "source_event_id": uuid4(), "payload_digest": "b" * 64},
    )
    service = AnalyticsAggregationService()
    assert service.rebuild_day(day)["resources"] == 1
    assert service.rebuild_day(day)["resources"] == 1
    metric = ResourceMetricDaily.objects.get(reporting_date=day, resource_id=resource_id)
    assert metric.reader_session_count == 1
    assert metric.ebook_progress_count == 1


@pytest.mark.django_db
def test_trending_fails_closed_without_approved_policy():
    response = TrendingService().rankings(
        metric="most_purchased", period="week", category_id=None
    )
    assert response["available"] is False
    assert response["reason"] == "RANKING_POLICY_NOT_CONFIGURED"
    assert response["results"] == []


@pytest.mark.django_db
def test_unavailable_source_metric_is_not_fabricated():
    TrendingPolicy.objects.create(
        metric="most_viewed",
        version=1,
        enabled=True,
        minimum_activity_count=3,
        approval_reference="approved-test",
    )
    batch = TrendingService().create_snapshot(metric="most_viewed", period="today")
    assert batch.status == "insufficient_data"
    assert batch.reason_code == "SOURCE_NOT_IMPLEMENTED"
    assert batch.items.count() == 0
