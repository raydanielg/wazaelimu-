from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.analytics_bi.models import AnalyticsEvent, ResourceMetricDaily


class AnalyticsAggregationService:
    def rebuild_day(self, reporting_date: date):
        events = AnalyticsEvent.objects.filter(
            reporting_date=reporting_date, qualification_status="qualified"
        )
        rows = list(
            events.values(
                "resource_id",
                "creator_reference",
                "category_id",
                "resource_type_code",
            )
            .annotate(
                purchases=Count("id", filter=Q(event_type="purchase.captured")),
                reader_sessions=Count("id", filter=Q(event_type="reader.session_started")),
                ebook_progress=Count("id", filter=Q(event_type="ebook.progress_updated")),
                completions=Count("id", filter=Q(event_type="learning.completed")),
            )
            .order_by("resource_id")
        )
        timestamp = timezone.now()
        projections = [
            ResourceMetricDaily(
                reporting_date=reporting_date,
                resource_id=row["resource_id"],
                creator_reference=row["creator_reference"],
                category_id=row["category_id"],
                resource_type_code=row["resource_type_code"],
                purchase_count=row["purchases"],
                reader_session_count=row["reader_sessions"],
                ebook_progress_count=row["ebook_progress"],
                completion_count=row["completions"],
                rebuilt_at=timestamp,
            )
            for row in rows
        ]
        with transaction.atomic():
            ResourceMetricDaily.objects.filter(reporting_date=reporting_date).delete()
            ResourceMetricDaily.objects.bulk_create(projections, batch_size=1000)
        return {"reporting_date": reporting_date.isoformat(), "resources": len(projections)}

    def rebuild_range(self, start: date, end: date):
        if end < start:
            raise ValueError("End date must not precede start date.")
        day = start
        report = {"days": 0, "resources": 0}
        while day <= end:
            result = self.rebuild_day(day)
            report["days"] += 1
            report["resources"] += result["resources"]
            day += timedelta(days=1)
        return report

    def aggregate_recent_days(self, days=3):
        today = timezone.localdate()
        return self.rebuild_range(today - timedelta(days=max(0, days - 1)), today)
