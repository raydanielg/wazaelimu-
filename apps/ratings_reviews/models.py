import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

REVIEW_STATUSES = (
    ("pending_moderation", "Pending moderation"),
    ("published", "Published"),
    ("rejected", "Rejected"),
    ("hidden", "Hidden"),
    ("removed", "Removed"),
)
REPORT_REASONS = (
    "spam",
    "harassment",
    "hate_or_abuse",
    "personal_information",
    "irrelevant_content",
    "fake_review",
    "conflict_of_interest",
    "copyright_or_legal_concern",
    "other",
)
ELIGIBILITY_TYPES = (
    ("verified_purchase", "Verified purchase"),
    ("institutional_license", "Institutional access"),
    ("approved_free_access", "Approved free access"),
    ("other_approved_interaction", "Approved interaction"),
)
RISK_LEVELS = (
    ("normal", "Normal"),
    ("low_risk", "Low risk"),
    ("medium_risk", "Medium risk"),
    ("high_risk", "High risk"),
    ("investigation_required", "Investigation required"),
)


class ResourceReview(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource_id = models.UUIDField(db_index=True)
    resource_version_id = models.UUIDField(null=True, blank=True, db_index=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="resource_reviews"
    )
    rating_value = models.PositiveSmallIntegerField()
    review_title = models.CharField(max_length=120, blank=True)
    review_body = models.TextField(max_length=3000, blank=True)
    body_digest = models.CharField(max_length=64, blank=True, db_index=True)
    eligibility_type = models.CharField(max_length=32, choices=ELIGIBILITY_TYPES)
    verification_status = models.CharField(max_length=16, default="verified")
    review_status = models.CharField(
        max_length=24, choices=REVIEW_STATUSES, default="pending_moderation", db_index=True
    )
    moderation_reference_id = models.UUIDField(null=True, blank=True, db_index=True)
    risk_level = models.CharField(max_length=32, choices=RISK_LEVELS, default="normal", db_index=True)
    risk_reasons = models.JSONField(default=list, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    edited_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("resource_id", "author"),
                name="ratings_review_author_resource_unique",
            ),
            models.CheckConstraint(
                condition=Q(rating_value__gte=1) & Q(rating_value__lte=5),
                name="ratings_review_value_1_to_5",
            ),
        )
        indexes = (
            models.Index(fields=("resource_id", "review_status", "-published_at")),
            models.Index(fields=("author", "-created_at")),
            models.Index(fields=("review_status", "risk_level", "-created_at")),
        )


class ReviewEligibilityRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    review = models.OneToOneField(
        ResourceReview, on_delete=models.PROTECT, related_name="eligibility_record"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    resource_id = models.UUIDField(db_index=True)
    eligibility_type = models.CharField(max_length=32, choices=ELIGIBILITY_TYPES)
    entitlement_reference = models.UUIDField(db_index=True)
    source_order_item_reference = models.UUIDField(null=True, blank=True)
    eligibility_checked_at = models.DateTimeField(default=timezone.now)
    eligibility_policy_version = models.CharField(max_length=40, default="1")
    status = models.CharField(max_length=16, default="valid", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ReviewRevision(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    review = models.ForeignKey(
        ResourceReview, on_delete=models.PROTECT, related_name="revisions"
    )
    revision_number = models.PositiveIntegerField()
    previous_rating_value = models.PositiveSmallIntegerField()
    previous_title = models.CharField(max_length=120, blank=True)
    previous_body = models.TextField(max_length=3000, blank=True)
    new_rating_value = models.PositiveSmallIntegerField()
    new_title = models.CharField(max_length=120, blank=True)
    new_body = models.TextField(max_length=3000, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    change_reason = models.CharField(max_length=240, blank=True)
    requires_moderation = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("review", "revision_number"),
                name="ratings_review_revision_number_unique",
            ),
            models.CheckConstraint(
                condition=Q(previous_rating_value__gte=1) & Q(previous_rating_value__lte=5),
                name="ratings_revision_previous_value_valid",
            ),
            models.CheckConstraint(
                condition=Q(new_rating_value__gte=1) & Q(new_rating_value__lte=5),
                name="ratings_revision_new_value_valid",
            ),
        )
        ordering = ("review_id", "revision_number")

    def save(self, *args, **kwargs):
        if self.pk and type(self)._default_manager.filter(pk=self.pk).exists():
            raise ValueError("Review revisions are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Review revisions cannot be deleted.")


class RatingSummary(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource_id = models.UUIDField(unique=True, db_index=True)
    average_rating = models.DecimalField(max_digits=4, decimal_places=2, default=0)
    total_eligible_ratings = models.PositiveIntegerField(default=0)
    rating_1_count = models.PositiveIntegerField(default=0)
    rating_2_count = models.PositiveIntegerField(default=0)
    rating_3_count = models.PositiveIntegerField(default=0)
    rating_4_count = models.PositiveIntegerField(default=0)
    rating_5_count = models.PositiveIntegerField(default=0)
    verified_rating_count = models.PositiveIntegerField(default=0)
    last_calculated_at = models.DateTimeField(null=True, blank=True)
    projection_version = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=Q(average_rating__gte=0) & Q(average_rating__lte=5),
                name="ratings_summary_average_0_to_5",
            ),
            models.CheckConstraint(
                condition=Q(
                    total_eligible_ratings=F("rating_1_count")
                    + F("rating_2_count")
                    + F("rating_3_count")
                    + F("rating_4_count")
                    + F("rating_5_count")
                ),
                name="ratings_summary_count_matches_distribution",
            ),
            models.CheckConstraint(
                condition=Q(verified_rating_count__lte=F("total_eligible_ratings")),
                name="ratings_summary_verified_lte_total",
            ),
        )


class ReviewReport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    review = models.ForeignKey(
        ResourceReview, on_delete=models.PROTECT, related_name="reports"
    )
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="review_reports"
    )
    report_reason = models.CharField(max_length=40, choices=tuple((x, x) for x in REPORT_REASONS))
    additional_details = models.CharField(max_length=1000, blank=True)
    status = models.CharField(
        max_length=20,
        choices=(("open", "Open"), ("triaged", "Triaged"), ("closed", "Closed")),
        default="open",
        db_index=True,
    )
    moderation_reference_id = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("review", "reporter"), name="ratings_reporter_review_unique"
            ),
        )
        indexes = (models.Index(fields=("status", "-created_at")),)


class RatingEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.UUIDField(unique=True)
    idempotency_key = models.CharField(max_length=180, unique=True)
    request_digest = models.CharField(max_length=64)
    resource_id = models.UUIDField(db_index=True)
    review = models.ForeignKey(
        ResourceReview, on_delete=models.PROTECT, related_name="rating_events"
    )
    actor_reference = models.UUIDField(null=True, blank=True, db_index=True)
    event_type = models.CharField(max_length=60, db_index=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    source = models.CharField(max_length=32, default="customer_api")
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)
    received_at = models.DateTimeField(auto_now_add=True)
    metadata = models.JSONField(default=dict, blank=True)

    def save(self, *args, **kwargs):
        if self.pk and type(self)._default_manager.filter(pk=self.pk).exists():
            raise ValueError("Rating events are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Rating events cannot be deleted.")


class RatingIntegrityEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    review = models.ForeignKey(
        ResourceReview, on_delete=models.PROTECT, related_name="integrity_events"
    )
    risk_level = models.CharField(max_length=32, choices=RISK_LEVELS, db_index=True)
    reason_codes = models.JSONField(default=list)
    status = models.CharField(
        max_length=16,
        choices=(("open", "Open"), ("reviewed", "Reviewed"), ("cleared", "Cleared"), ("confirmed", "Confirmed")),
        default="open",
        db_index=True,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    resolution_reason = models.CharField(max_length=300, blank=True)
    detected_at = models.DateTimeField(default=timezone.now, db_index=True)
    resolved_at = models.DateTimeField(null=True, blank=True)


class RatingOutboxEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.UUIDField(default=uuid.uuid4, unique=True)
    idempotency_key = models.CharField(max_length=180, unique=True)
    event_type = models.CharField(max_length=60, db_index=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    resource_id = models.UUIDField(db_index=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(
        max_length=16,
        choices=(("pending", "Pending"), ("dispatched", "Dispatched"), ("failed", "Failed")),
        default="pending",
        db_index=True,
    )
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("status", "available_at")),)
