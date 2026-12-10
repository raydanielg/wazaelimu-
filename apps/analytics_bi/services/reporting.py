import hashlib
import json
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.utils import timezone

from apps.analytics_bi.models import (
    AnalyticsDataQualityException,
    KPIDailySnapshot,
    ReportRun,
    ResourceMetricDaily,
)
from apps.commerce.models import Order
from apps.creators.models import CreatorProfile
from apps.payments.models import PaymentAttempt
from apps.resources.models import Resource

REPORTS = {
    "overview": ("Platform overview", "operational"),
    "content": ("Content performance", "content"),
    "engagement": ("Qualified engagement", "engagement"),
    "finance": ("Financial reporting", "financial"),
}


class AnalyticsReportingService:
    def overview(self):
        User = get_user_model()
        return {
            "registered_users": User.objects.filter(is_active=True).count(),
            "creators": CreatorProfile.objects.count(),
            "published_resources": Resource.objects.filter(
                lifecycle_status="published",
                visibility_status="public",
                current_published_version__version_status="published",
            ).count(),
            "paid_orders": Order.objects.filter(status__in=("paid", "partially_refunded")).count(),
            "open_data_quality_exceptions": AnalyticsDataQualityException.objects.filter(
                status__in=("new", "under_review")
            ).count(),
            "finance": {"available": False, "reason": "FINANCE_LEDGER_NOT_IMPLEMENTED"},
            "platform_availability": {
                "available": False,
                "reason": "HISTORICAL_MONITORING_SOURCE_NOT_IMPLEMENTED",
            },
        }

    def content(self):
        return {
            "published_resources": Resource.objects.filter(
                lifecycle_status="published",
                visibility_status="public",
                current_published_version__version_status="published",
            ).count(),
            "pending_moderation_cases": self._pending_moderation(),
            "finance_values": "not_provided",
        }

    @staticmethod
    def _pending_moderation():
        from apps.moderation.models import ModerationCase

        return ModerationCase.objects.filter(
            status__in=("received", "assigned", "in_review", "pending_decision")
        ).count()

    def engagement(self, *, start_date=None, end_date=None, resource_ids=None):
        rows = ResourceMetricDaily.objects.all()
        if start_date:
            rows = rows.filter(reporting_date__gte=start_date)
        if end_date:
            rows = rows.filter(reporting_date__lte=end_date)
        if resource_ids is not None:
            rows = rows.filter(resource_id__in=resource_ids)
        values = rows.aggregate(
            purchases=Sum("purchase_count"),
            reader_sessions=Sum("reader_session_count"),
            ebook_progress=Sum("ebook_progress_count"),
            completions=Sum("completion_count"),
        )
        return {
            "metrics": {key: int(value or 0) for key, value in values.items()},
            "qualified_only": True,
            "student_level_data": False,
            "availability": {
                "views": "source_not_implemented",
                "confirmed_downloads": "source_not_implemented",
                "video_playback": "source_not_implemented",
            },
        }

    def creator_engagement(self, user):
        profile = CreatorProfile.objects.filter(user=user).first()
        if not profile:
            return {"available": False, "reason": "CREATOR_PROFILE_REQUIRED"}
        resource_ids = Resource.objects.filter(
            owner_type="creator", owner_id=profile.pk
        ).values_list("id", flat=True)
        data = self.engagement(resource_ids=resource_ids)
        data["available"] = True
        data["scope"] = "requesting_creator_owned_resources"
        return data

    def run_report(self, *, key, actor, parameters=None, correlation_id=""):
        if key not in REPORTS:
            raise ValueError("Unknown report key.")
        parameters = parameters or {}
        stored_parameters = {
            key: value.isoformat() if hasattr(value, "isoformat") else value
            for key, value in parameters.items()
        }
        run = ReportRun.objects.create(
            report_key=key,
            requested_by=actor,
            parameters=stored_parameters,
            status="running",
            correlation_id=correlation_id[:100],
        )
        if key == "overview":
            result = self.overview()
        elif key == "content":
            result = self.content()
        elif key == "engagement":
            result = self.engagement(
                start_date=parameters.get("start_date"),
                end_date=parameters.get("end_date"),
            )
        else:
            result = {"available": False, "reason": "FINANCE_LEDGER_NOT_IMPLEMENTED"}
        encoded = json.dumps(result, sort_keys=True, separators=(",", ":"), default=str)
        run.result = result
        run.result_digest = hashlib.sha256(encoded.encode()).hexdigest()
        run.row_count = len(result)
        run.status = "completed"
        run.completed_at = timezone.now()
        run.save(
            update_fields=(
                "result",
                "result_digest",
                "row_count",
                "status",
                "completed_at",
            )
        )
        return run


class KPIService:
    """Daily measures with explicit source gaps and no unapproved targets."""

    UNAVAILABLE = {
        "conversion_rate": "QUALIFIED_PRODUCT_DETAIL_SESSIONS_NOT_AVAILABLE",
        "refund_rate": "FINANCE_LEDGER_NOT_IMPLEMENTED",
        "creator_payout_sla": "FINANCE_PAYOUT_POLICY_NOT_AVAILABLE",
        "platform_availability": "HISTORICAL_MONITORING_SOURCE_NOT_AVAILABLE",
        "trending_integrity": "CLIENT_EVENT_INTEGRITY_FILTERS_NOT_AVAILABLE",
    }

    def calculate_day(self, reporting_date):
        zone = ZoneInfo(settings.TIME_ZONE)
        start = datetime.combine(reporting_date, time.min, tzinfo=zone).astimezone(UTC)
        end = datetime.combine(
            reporting_date + timedelta(days=1), time.min, tzinfo=zone
        ).astimezone(UTC)
        attempts = PaymentAttempt.objects.filter(
            initiated_at__gte=start, initiated_at__lt=end
        ).exclude(status__in=("cancelled", "expired"))
        denominator = attempts.count()
        numerator = attempts.filter(status="captured").count()
        measured = {
            "payment_success_rate": (
                (numerator * 100 / denominator) if denominator else None,
                "percent",
                "measured" if denominator else "unavailable",
                "" if denominator else "NO_ELIGIBLE_PAYMENT_ATTEMPTS",
            ),
        }
        for key, reason in self.UNAVAILABLE.items():
            measured[key] = (None, "", "unavailable", reason)
        for key, (value, unit, status, reason) in measured.items():
            KPIDailySnapshot.objects.update_or_create(
                kpi_key=key,
                reporting_date=reporting_date,
                defaults={
                    "value": value,
                    "unit": unit,
                    "status": status,
                    "unavailable_reason": reason,
                    "target_status": "not_configured",
                    "source_summary": {
                        "initiated_attempts": denominator,
                        "captured_attempts": numerator,
                    }
                    if key == "payment_success_rate"
                    else {},
                    "calculated_at": timezone.now(),
                },
            )
        return len(measured)
