import hashlib
import uuid

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.ratings_reviews.integrations.eligibility import RatingEligibilityService
from apps.ratings_reviews.integrations.moderation import ReviewModerationIntegration
from apps.ratings_reviews.models import (
    RatingEvent,
    RatingIntegrityEvent,
    ResourceReview,
    ReviewEligibilityRecord,
    ReviewReport,
    ReviewRevision,
)
from apps.ratings_reviews.services.aggregation import RatingAggregationService
from apps.ratings_reviews.services.events import record_rating_event, request_digest
from apps.ratings_reviews.services.integrity import (
    RatingIntegrityService,
    clean_review_text,
)
from apps.ratings_reviews.services.policy import RatingPolicy


class ReviewService:
    def __init__(
        self,
        *,
        eligibility=None,
        integrity=None,
        aggregation=None,
        moderation=None,
        policy=None,
    ):
        self.eligibility = eligibility or RatingEligibilityService()
        self.integrity = integrity or RatingIntegrityService()
        self.aggregation = aggregation or RatingAggregationService()
        self.moderation = moderation or ReviewModerationIntegration()
        self.policy = policy or RatingPolicy()

    def submit(
        self,
        *,
        user,
        resource_id,
        rating,
        title="",
        body="",
        idempotency_key="",
        correlation_id="",
    ):
        title = clean_review_text(title, field="review_title", maximum=120)
        body = clean_review_text(body, field="review_body", maximum=3000)
        if (title or body) and not self.policy.review_text_enabled():
            raise DomainError("Written reviews are not enabled.", code="REVIEW_TEXT_DISABLED")
        if not isinstance(rating, int) or isinstance(rating, bool) or not (
            1 <= rating <= self.policy.maximum_rating()
        ):
            raise DomainError("Rating value is invalid.", code="RATING_VALUE_INVALID")
        if not idempotency_key or len(idempotency_key) > 180:
            raise DomainError("A valid idempotency key is required.", code="IDEMPOTENCY_KEY_REQUIRED")

        digest = request_digest(
            {"resource_id": str(resource_id), "rating": rating, "title": title, "body": body}
        )
        key_hash = hashlib.sha256(
            f"{user.pk}:{resource_id}:{idempotency_key}".encode()
        ).hexdigest()
        replay = RatingEvent.objects.filter(idempotency_key=f"{key_hash}:rating").first()
        if replay:
            if replay.actor_reference != user.pk or replay.request_digest != digest:
                raise DomainError(
                    "Idempotency key was already used for a different request.",
                    code="IDEMPOTENCY_CONFLICT",
                    status_code=409,
                )
            return replay.review, True

        eligibility = self.eligibility.check(user=user, resource_id=resource_id)
        if not eligibility["allowed"]:
            raise DomainError(
                "A qualifying active resource interaction is required.",
                code=eligibility["reason_code"],
                status_code=403,
            )
        try:
            self.integrity.assert_not_self_review(user=user, resource_id=resource_id)
        except PermissionDenied:
            raise
        except ValueError as exc:
            raise DomainError(str(exc), code="RESOURCE_NOT_AVAILABLE", status_code=404) from exc
        risk = self.integrity.assess(user=user, resource_id=resource_id, body=body)
        status = (
            "published"
            if not title and not body and risk["risk_level"] == "normal"
            else "pending_moderation"
        )
        try:
            with transaction.atomic():
                review = ResourceReview.objects.create(
                    resource_id=resource_id,
                    resource_version_id=eligibility["resource_version_id"],
                    author=user,
                    rating_value=rating,
                    review_title=title,
                    review_body=body,
                    body_digest=risk["body_digest"],
                    eligibility_type=eligibility["eligibility_type"],
                    verification_status="verified",
                    review_status=status,
                    risk_level=risk["risk_level"],
                    risk_reasons=risk["reason_codes"],
                    published_at=timezone.now() if status == "published" else None,
                )
                ReviewEligibilityRecord.objects.create(
                    review=review,
                    user=user,
                    resource_id=resource_id,
                    eligibility_type=eligibility["eligibility_type"],
                    entitlement_reference=eligibility["entitlement_reference"],
                    source_order_item_reference=eligibility["source_order_item_reference"],
                    eligibility_checked_at=eligibility["checked_at"],
                    eligibility_policy_version=eligibility["policy_version"],
                )
                if risk["risk_level"] != "normal":
                    RatingIntegrityEvent.objects.create(
                        review=review,
                        risk_level=risk["risk_level"],
                        reason_codes=risk["reason_codes"],
                    )
                event_metadata = {
                    "eligibility_type": eligibility["eligibility_type"],
                    "review_status": status,
                }
                record_rating_event(
                    key=f"{key_hash}:rating",
                    event_type="rating.submitted",
                    review=review,
                    actor=user,
                    metadata=event_metadata,
                    payload_digest=digest,
                    correlation_id=correlation_id,
                )
                if title or body:
                    record_rating_event(
                        key=f"{key_hash}:review",
                        event_type="review.submitted",
                        review=review,
                        actor=user,
                        metadata=event_metadata,
                        payload_digest=digest,
                        correlation_id=correlation_id,
                    )
                    self.moderation.record(
                        event_type="review.submitted",
                        review=review,
                        actor=user,
                        reason_code="pending_moderation",
                        correlation_id=correlation_id,
                    )
                if status == "published":
                    self.aggregation.recalculate(resource_id, correlation_id=correlation_id)
                return review, False
        except IntegrityError as exc:
            raise DomainError(
                "A review already exists for this resource.",
                code="REVIEW_ALREADY_EXISTS",
                status_code=409,
            ) from exc

    def update(
        self,
        *,
        user,
        review_id,
        data,
        idempotency_key="",
        reason="",
        correlation_id="",
    ):
        title = (
            clean_review_text(data["review_title"], field="review_title", maximum=120)
            if "review_title" in data
            else None
        )
        body = (
            clean_review_text(data["review_body"], field="review_body", maximum=3000)
            if "review_body" in data
            else None
        )
        if (title or body) and not self.policy.review_text_enabled():
            raise DomainError("Written reviews are not enabled.", code="REVIEW_TEXT_DISABLED")
        if not idempotency_key or len(idempotency_key) > 180:
            raise DomainError("A valid idempotency key is required.", code="IDEMPOTENCY_KEY_REQUIRED")
        try:
            rating = data.get("rating_value")
            if rating is not None and (
                not isinstance(rating, int)
                or isinstance(rating, bool)
                or not 1 <= rating <= self.policy.maximum_rating()
            ):
                raise DomainError("Rating value is invalid.", code="RATING_VALUE_INVALID")
            with transaction.atomic():
                review = ResourceReview.objects.select_for_update().filter(
                    pk=review_id, author=user
                ).first()
                if review is None:
                    raise DomainError("Review was not found.", code="NOT_FOUND", status_code=404)
                title = title if title is not None else review.review_title
                body = body if body is not None else review.review_body
                if (title or body) and not self.policy.review_text_enabled():
                    raise DomainError(
                        "Written reviews are not enabled.", code="REVIEW_TEXT_DISABLED"
                    )
                if rating is None:
                    rating = review.rating_value
                eligibility = self.eligibility.check(user=user, resource_id=review.resource_id)
                if not eligibility["allowed"]:
                    raise DomainError(
                        "An active qualifying interaction is required to edit this review.",
                        code=eligibility["reason_code"],
                        status_code=403,
                    )
                self.integrity.assert_not_self_review(user=user, resource_id=review.resource_id)
                risk = self.integrity.assess(user=user, resource_id=review.resource_id, body=body)
                digest = request_digest(
                    {
                        "review_id": str(review.pk),
                        "rating": rating,
                        "title": title,
                        "body": body,
                    }
                )
                key_hash = hashlib.sha256(
                    f"{user.pk}:{review.resource_id}:{idempotency_key}".encode()
                ).hexdigest()
                prior = RatingEvent.objects.filter(
                    idempotency_key=f"{key_hash}:rating"
                ).first()
                if prior:
                    if prior.actor_reference != user.pk or prior.request_digest != digest:
                        raise DomainError(
                            "Idempotency key was already used for a different request.",
                            code="IDEMPOTENCY_CONFLICT",
                            status_code=409,
                        )
                    return prior.review, True
                revision_number = (
                    review.revisions.aggregate(maximum=Max("revision_number"))["maximum"] or 0
                ) + 1
                previous_status = review.review_status
                ReviewRevision.objects.create(
                    review=review,
                    revision_number=revision_number,
                    previous_rating_value=review.rating_value,
                    previous_title=review.review_title,
                    previous_body=review.review_body,
                    new_rating_value=rating,
                    new_title=title,
                    new_body=body,
                    changed_by=user,
                    change_reason=reason[:240],
                    requires_moderation=self.policy.edit_requires_moderation(),
                )
                review.rating_value = rating
                review.review_title = title
                review.review_body = body
                review.body_digest = risk["body_digest"]
                review.eligibility_type = eligibility["eligibility_type"]
                review.risk_level = risk["risk_level"]
                review.risk_reasons = risk["reason_codes"]
                review.review_status = (
                    "pending_moderation"
                    if self.policy.edit_requires_moderation()
                    or title
                    or body
                    or risk["risk_level"] != "normal"
                    else "published"
                )
                review.edited_at = timezone.now()
                review.published_at = (
                    timezone.now() if review.review_status == "published" else None
                )
                review.save()
                record = review.eligibility_record
                record.eligibility_type = eligibility["eligibility_type"]
                record.entitlement_reference = eligibility["entitlement_reference"]
                record.source_order_item_reference = eligibility["source_order_item_reference"]
                record.eligibility_checked_at = eligibility["checked_at"]
                record.eligibility_policy_version = eligibility["policy_version"]
                record.status = "valid"
                record.save()
                if risk["risk_level"] != "normal":
                    RatingIntegrityEvent.objects.create(
                        review=review,
                        risk_level=risk["risk_level"],
                        reason_codes=risk["reason_codes"],
                    )
                event_metadata = {
                    "eligibility_type": eligibility["eligibility_type"],
                    "review_status": review.review_status,
                    "previous_status": previous_status,
                }
                record_rating_event(
                    key=f"{key_hash}:rating",
                    event_type="rating.updated",
                    review=review,
                    actor=user,
                    metadata=event_metadata,
                    payload_digest=digest,
                    correlation_id=correlation_id,
                )
                self.moderation.record(
                    event_type="review.updated",
                    review=review,
                    actor=user,
                    reason_code="re_moderation_required",
                    correlation_id=correlation_id,
                )
                if title or body:
                    record_rating_event(
                        key=f"{key_hash}:review",
                        event_type="review.updated",
                        review=review,
                        actor=user,
                        metadata=event_metadata,
                        payload_digest=digest,
                        correlation_id=correlation_id,
                    )
                self.aggregation.recalculate(
                    review.resource_id, correlation_id=correlation_id
                )
                return review, False
        except IntegrityError as exc:
            raise DomainError("Review update conflicted with another request.", code="REVIEW_CONFLICT", status_code=409) from exc

    def remove(self, *, user, review_id, correlation_id=""):
        with transaction.atomic():
            review = ResourceReview.objects.select_for_update().filter(
                pk=review_id, author=user
            ).first()
            if review is None:
                raise DomainError("Review was not found.", code="NOT_FOUND", status_code=404)
            if review.review_status != "removed":
                review.review_status = "removed"
                review.save(update_fields=("review_status", "updated_at"))
                key = f"review.removed:{review.pk}:{uuid.uuid4()}"
                record_rating_event(
                    key=key,
                    event_type="review.removed",
                    review=review,
                    actor=user,
                    metadata={"review_status": "removed"},
                    correlation_id=correlation_id,
                )
                self.moderation.record(
                    event_type="review.removed",
                    review=review,
                    actor=user,
                    reason_code="author_removed",
                    correlation_id=correlation_id,
                )
                self.aggregation.recalculate(
                    review.resource_id, correlation_id=correlation_id
                )
        return review

    def report(self, *, reporter, review_id, reason, details="", correlation_id=""):
        review = ResourceReview.objects.filter(
            pk=review_id,
            review_status="published",
            verification_status="verified",
            eligibility_record__status="valid",
        ).first()
        if review is None:
            raise DomainError("Review was not found.", code="NOT_FOUND", status_code=404)
        details = clean_review_text(details, field="additional_details", maximum=1000)
        report, created = ReviewReport.objects.get_or_create(
            review=review,
            reporter=reporter,
            defaults={"report_reason": reason, "additional_details": details},
        )
        if created:
            report.moderation_reference_id = self.moderation.record(
                event_type="review.reported",
                review=review,
                actor=reporter,
                reason_code=reason,
                reason=details,
                correlation_id=correlation_id,
            ).pk
            report.save(update_fields=("moderation_reference_id",))
            record_rating_event(
                key=f"review.reported:{report.pk}",
                event_type="review.reported",
                review=review,
                actor=reporter,
                metadata={"report_reason": reason},
                correlation_id=correlation_id,
            )
        return report, created

    def moderate(
        self, *, review_id, actor, action, reason_code, reason, correlation_id=""
    ):
        if action not in {"publish", "reject", "hide", "remove", "restore"}:
            raise DomainError("Moderation action is invalid.", code="INVALID_ACTION")
        if not reason_code.strip() or not reason.strip():
            raise DomainError("A reason code and reason are required.", code="REASON_REQUIRED")
        with transaction.atomic():
            review = ResourceReview.objects.select_for_update().filter(pk=review_id).first()
            if review is None:
                raise DomainError("Review was not found.", code="NOT_FOUND", status_code=404)
            old_status = review.review_status
            transitions = {
                "publish": {"pending_moderation", "hidden"},
                "reject": {"pending_moderation"},
                "hide": {"published"},
                "remove": {"published", "hidden", "rejected"},
                "restore": {"hidden"},
            }
            if old_status not in transitions[action]:
                raise DomainError("Review cannot make this transition.", code="REVIEW_TRANSITION_INVALID", status_code=409)
            new_status = {
                "publish": "published",
                "restore": "published",
                "reject": "rejected",
                "hide": "hidden",
                "remove": "removed",
            }[action]
            review.review_status = new_status
            if new_status == "published":
                review.published_at = review.published_at or timezone.now()
            review.moderation_reference_id = self.moderation.record(
                event_type=f"review.{action}",
                review=review,
                actor=actor,
                reason_code=reason_code,
                reason=reason,
                correlation_id=correlation_id,
            ).pk
            review.save()
            record_rating_event(
                key=f"review.moderated:{review.pk}:{uuid.uuid4()}",
                event_type=f"review.{action}",
                review=review,
                actor=actor,
                metadata={
                    "previous_status": old_status,
                    "new_status": new_status,
                    "reason_code": reason_code[:80],
                },
                correlation_id=correlation_id,
            )
            self.aggregation.recalculate(
                review.resource_id, correlation_id=correlation_id
            )
            return review
