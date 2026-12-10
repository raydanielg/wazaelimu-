import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

ANALYTICS_EVENT_TYPES = (
    ("purchase.captured", "Verified captured order item"),
    ("reader.session_started", "Authorized reader session"),
    ("ebook.progress_updated", "Validated ebook progress"),
    ("learning.completed", "Completed Module 15 progress record"),
)
TREND_METRICS = (
    ("most_purchased", "Most Purchased"),
    ("most_read", "Most Read"),
    ("most_engaged", "Most Engaged"),
    ("most_completed", "Most Completed"),
    ("top_rated", "Top Rated"),
    ("most_viewed", "Most Viewed"),
    ("most_downloaded", "Most Downloaded"),
)
TREND_PERIODS = (
    ("today", "Today"),
    ("week", "This Week"),
    ("month", "This Month"),
    ("year", "This Year"),
    ("all_time", "All Time"),
)


class AnalyticsSourceReceipt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_module = models.CharField(max_length=48)
    source_event_id = models.UUIDField()
    payload_digest = models.CharField(max_length=64)
    status = models.CharField(
        max_length=16,
        choices=(
            ("processing", "Processing"),
            ("processed", "Processed"),
            ("failed", "Failed"),
            ("conflict", "Conflict"),
        ),
        default="processing",
        db_index=True,
    )
    failure_code = models.CharField(max_length=80, blank=True)
    received_at = models.DateTimeField(default=timezone.now)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("source_module", "source_event_id"),
                name="analytics_source_receipt_unique",
            ),
        )
        indexes = (models.Index(fields=("status", "received_at")),)


class AnalyticsEvent(models.Model):
    """Minimized append-only fact; no user, session, IP, or raw source payload."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_module = models.CharField(max_length=48)
    source_event_id = models.UUIDField()
    source_line_reference = models.CharField(max_length=120, default="")
    event_type = models.CharField(max_length=64, choices=ANALYTICS_EVENT_TYPES, db_index=True)
    payload_digest = models.CharField(max_length=64)
    resource_id = models.UUIDField(db_index=True)
    creator_reference = models.UUIDField(null=True, blank=True, db_index=True)
    category_id = models.UUIDField(null=True, blank=True, db_index=True)
    resource_type_code = models.CharField(max_length=80, blank=True, db_index=True)
    occurred_at = models.DateTimeField(db_index=True)
    reporting_date = models.DateField(db_index=True)
    qualification_status = models.CharField(
        max_length=16,
        choices=(("qualified", "Qualified"), ("excluded", "Excluded")),
        default="qualified",
        db_index=True,
    )
    qualification_reason = models.CharField(max_length=80, blank=True)
    received_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("source_module", "source_event_id", "source_line_reference"),
                name="analytics_source_event_line_unique",
            ),
        )
        indexes = (
            models.Index(fields=("qualification_status", "reporting_date", "event_type")),
            models.Index(fields=("resource_id", "reporting_date", "event_type")),
            models.Index(fields=("creator_reference", "reporting_date", "event_type")),
        )

    def save(self, *args, **kwargs):
        if self.pk and type(self)._default_manager.filter(pk=self.pk).exists():
            raise ValueError("Analytics source facts are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Analytics source facts are append-only.")


class ResourceMetricDaily(models.Model):
    reporting_date = models.DateField()
    resource_id = models.UUIDField(db_index=True)
    creator_reference = models.UUIDField(null=True, blank=True, db_index=True)
    category_id = models.UUIDField(null=True, blank=True, db_index=True)
    resource_type_code = models.CharField(max_length=80, blank=True, db_index=True)
    purchase_count = models.PositiveIntegerField(default=0)
    reader_session_count = models.PositiveIntegerField(default=0)
    ebook_progress_count = models.PositiveIntegerField(default=0)
    completion_count = models.PositiveIntegerField(default=0)
    rebuilt_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=(
                    "reporting_date",
                    "resource_id",
                    "creator_reference",
                    "category_id",
                    "resource_type_code",
                ),
                name="analytics_resource_metric_daily_unique",
            ),
        )
        indexes = (
            models.Index(fields=("reporting_date", "category_id")),
            models.Index(fields=("creator_reference", "reporting_date")),
        )


class AnalyticsDataQualityException(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fingerprint = models.CharField(max_length=64, unique=True)
    source_module = models.CharField(max_length=48, blank=True)
    source_event_id = models.UUIDField(null=True, blank=True)
    exception_type = models.CharField(max_length=64, db_index=True)
    safe_summary = models.CharField(max_length=240)
    occurrence_count = models.PositiveIntegerField(default=1)
    status = models.CharField(
        max_length=20,
        choices=(
            ("new", "New"),
            ("under_review", "Under review"),
            ("resolved", "Resolved"),
            ("ignored_with_reason", "Ignored with reason"),
        ),
        default="new",
        db_index=True,
    )
    first_seen_at = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_reason = models.CharField(max_length=300, blank=True)


class TrendingPolicy(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    metric = models.CharField(max_length=32, choices=TREND_METRICS, db_index=True)
    version = models.PositiveIntegerField()
    enabled = models.BooleanField(default=False)
    minimum_activity_count = models.PositiveIntegerField(default=0)
    effective_from = models.DateTimeField(default=timezone.now)
    effective_until = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(default=timezone.now)
    approval_reference = models.CharField(max_length=160, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("metric", "version"), name="analytics_trending_policy_version_unique"
            ),
            models.UniqueConstraint(
                fields=("metric",),
                condition=models.Q(enabled=True, effective_until__isnull=True),
                name="analytics_trending_one_active_policy",
            ),
        )


class TrendingSnapshotBatch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category_id = models.UUIDField(null=True, blank=True, db_index=True)
    metric = models.CharField(max_length=32, choices=TREND_METRICS, db_index=True)
    period = models.CharField(max_length=16, choices=TREND_PERIODS, db_index=True)
    period_start = models.DateTimeField(null=True, blank=True)
    period_end = models.DateTimeField()
    policy_version = models.PositiveIntegerField()
    status = models.CharField(
        max_length=24,
        choices=(("ready", "Ready"), ("insufficient_data", "Insufficient data")),
        default="ready",
        db_index=True,
    )
    reason_code = models.CharField(max_length=80, blank=True)
    item_count = models.PositiveIntegerField(default=0)
    generated_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        indexes = (models.Index(fields=("metric", "period", "category_id", "-generated_at")),)


class TrendingSnapshotItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(TrendingSnapshotBatch, on_delete=models.CASCADE, related_name="items")
    resource_id = models.UUIDField(db_index=True)
    rank = models.PositiveSmallIntegerField()
    metric_value = models.DecimalField(max_digits=18, decimal_places=4)
    supporting_signals = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("batch", "resource_id"), name="analytics_trend_batch_resource_unique"
            ),
            models.UniqueConstraint(
                fields=("batch", "rank"), name="analytics_trend_batch_rank_unique"
            ),
        )


class KPIDailySnapshot(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kpi_key = models.CharField(max_length=80, db_index=True)
    reporting_date = models.DateField(db_index=True)
    value = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    unit = models.CharField(max_length=24, blank=True)
    status = models.CharField(
        max_length=20,
        choices=(("measured", "Measured"), ("partial", "Partial"), ("unavailable", "Unavailable")),
        default="measured",
    )
    unavailable_reason = models.CharField(max_length=100, blank=True)
    definition_version = models.PositiveIntegerField(default=1)
    target_value = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    target_status = models.CharField(max_length=24, default="not_configured")
    source_summary = models.JSONField(default=dict, blank=True)
    calculated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("kpi_key", "reporting_date"),
                name="analytics_kpi_daily_unique",
            ),
        )


class ReportRun(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report_key = models.CharField(max_length=80, db_index=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    parameters = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=16,
        choices=(
            ("queued", "Queued"),
            ("running", "Running"),
            ("completed", "Completed"),
            ("failed", "Failed"),
        ),
        default="queued",
        db_index=True,
    )
    result = models.JSONField(default=dict, blank=True)
    row_count = models.PositiveIntegerField(default=0)
    result_digest = models.CharField(max_length=64, blank=True)
    error_code = models.CharField(max_length=80, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)
