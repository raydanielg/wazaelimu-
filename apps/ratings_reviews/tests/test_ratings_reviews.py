import uuid
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from rest_framework.test import APIClient

from apps.commerce.models import Order, OrderItem, OrderPaymentReference
from apps.commerce.services.checkout_service import CheckoutService
from apps.common.exceptions import DomainError
from apps.core.models import FeatureFlag
from apps.entitlements.models import Entitlement, EntitlementPermission
from apps.identity.tests.conftest import create_verified_user
from apps.payments.models import (
    PaymentAttempt,
    PaymentMethodDefinition,
    PaymentProvider,
    ProviderAccount,
)
from apps.ratings_reviews.api.serializers import ReviewPublicSerializer, ReviewSubmitSerializer
from apps.ratings_reviews.integrations.eligibility import RatingEligibilityService
from apps.ratings_reviews.models import (
    RatingEvent,
    RatingOutboxEvent,
    RatingSummary,
    ResourceReview,
    ReviewEligibilityRecord,
    ReviewReport,
    ReviewRevision,
)
from apps.ratings_reviews.services.aggregation import RatingAggregationService
from apps.ratings_reviews.services.integrity import RatingIntegrityService
from apps.ratings_reviews.services.reviews import ReviewService
from apps.resources.models import Resource, ResourceTypeDefinition, ResourceVersion


@pytest.fixture
def customer(db):
    return create_verified_user(email=f"ratings-{uuid.uuid4().hex}@example.com")


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def resource(db):
    creator = create_verified_user(email=f"creator-{uuid.uuid4().hex}@example.com")
    from apps.creators.models import CreatorProfile

    profile = CreatorProfile.objects.create(
        user=creator, public_creator_name="Ratings Creator"
    )
    resource_type, _ = ResourceTypeDefinition.objects.get_or_create(
        code="ratings-book", defaults={"name": "Ratings book"}
    )
    item = Resource.objects.create(
        owner_type="creator",
        owner_id=profile.pk,
        primary_creator_profile_id=profile.pk,
        resource_type=resource_type,
        title="Reviewable resource",
        slug=f"ratings-{uuid.uuid4().hex}",
        lifecycle_status="published",
        visibility_status="public",
    )
    version = ResourceVersion.objects.create(
        resource=item,
        version_number=1,
        title_snapshot=item.title,
        version_status="published",
    )
    item.current_published_version = version
    item.save(update_fields=("current_published_version", "updated_at"))
    return item


class Eligible:
    def check(self, *, user, resource_id):
        resource = Resource.objects.get(pk=resource_id)
        return {
            "allowed": True,
            "eligibility_type": "verified_purchase",
            "entitlement_reference": uuid.uuid4(),
            "source_order_item_reference": uuid.uuid4(),
            "resource_version_id": resource.current_published_version_id,
            "policy_version": "test",
            "checked_at": resource.updated_at,
        }


class SafeIntegrity:
    def assert_not_self_review(self, *, user, resource_id):
        return None

    def assess(self, *, user, resource_id, body):
        import hashlib

        return {
            "risk_level": "normal",
            "reason_codes": [],
            "body_digest": hashlib.sha256(body.encode()).hexdigest(),
        }


class ModerationRecorder:
    def record(self, **kwargs):
        return SimpleNamespace(pk=uuid.uuid4())


@pytest.fixture
def review_service():
    return ReviewService(
        eligibility=Eligible(),
        integrity=SafeIntegrity(),
        aggregation=RatingAggregationService(),
        moderation=ModerationRecorder(),
    )


def test_rating_submission_is_eligible_idempotent_and_aggregated(customer, resource, review_service):
    review, replay = review_service.submit(
        user=customer,
        resource_id=resource.pk,
        rating=5,
        idempotency_key="rating-request-1",
    )
    assert not replay
    assert review.review_status == "published"
    summary = RatingSummary.objects.get(resource_id=resource.pk)
    assert summary.average_rating == 5
    assert summary.total_eligible_ratings == 1
    assert summary.rating_5_count == 1
    assert summary.verified_rating_count == 1
    assert RatingEvent.objects.filter(review=review, event_type="rating.submitted").exists()
    assert RatingOutboxEvent.objects.filter(
        resource_id=resource.pk, event_type="rating.submitted"
    ).exists()

    again, replay = review_service.submit(
        user=customer,
        resource_id=resource.pk,
        rating=5,
        idempotency_key="rating-request-1",
    )
    assert replay and again.pk == review.pk
    assert ResourceReview.objects.filter(resource_id=resource.pk, author=customer).count() == 1
    with pytest.raises(DomainError) as exc:
        review_service.submit(
            user=customer,
            resource_id=resource.pk,
            rating=4,
            idempotency_key="rating-request-1",
        )
    assert exc.value.code == "IDEMPOTENCY_CONFLICT"
    with pytest.raises(DomainError) as duplicate:
        review_service.submit(
            user=customer,
            resource_id=resource.pk,
            rating=5,
            idempotency_key="rating-request-duplicate",
        )
    assert duplicate.value.code == "REVIEW_ALREADY_EXISTS"
    assert ResourceReview.objects.filter(resource_id=resource.pk, author=customer).count() == 1


@pytest.mark.parametrize("rating", [0, -1, 6, Decimal("4.5"), True])
def test_rating_values_are_strictly_validated(customer, resource, review_service, rating):
    with pytest.raises(DomainError) as exc:
        review_service.submit(
            user=customer,
            resource_id=resource.pk,
            rating=rating,
            idempotency_key=f"invalid-{uuid.uuid4()}",
        )
    assert exc.value.code == "RATING_VALUE_INVALID"


def test_written_review_waits_for_moderation_and_edit_keeps_revision(
    customer, resource, review_service
):
    review, _ = review_service.submit(
        user=customer,
        resource_id=resource.pk,
        rating=4,
        title="Helpful",
        body="Clear explanations.",
        idempotency_key="review-request-1",
    )
    assert review.review_status == "pending_moderation"
    assert RatingSummary.objects.filter(resource_id=resource.pk).count() == 0
    review = review_service.moderate(
        review_id=review.pk,
        actor=customer,
        action="publish",
        reason_code="approved",
        reason="Review contains relevant feedback.",
    )
    assert review.review_status == "published"
    assert RatingAggregationService().public_data(resource.pk)["total_ratings"] == 1

    updated, replay = review_service.update(
        user=customer,
        review_id=review.pk,
        data={"rating_value": 3, "review_title": "Updated", "review_body": "More detail."},
        idempotency_key="review-request-2",
    )
    assert not replay
    assert updated.review_status == "pending_moderation"
    revision = ReviewRevision.objects.get(review=updated)
    assert revision.previous_rating_value == 4
    assert revision.new_rating_value == 3
    assert revision.requires_moderation
    assert RatingAggregationService().public_data(resource.pk)["total_ratings"] == 0


def test_partial_rating_edit_preserves_unmentioned_text(customer, resource, review_service):
    review, _ = review_service.submit(
        user=customer,
        resource_id=resource.pk,
        rating=4,
        title="Useful",
        body="Good explanation.",
        idempotency_key="partial-review",
    )
    review_service.moderate(
        review_id=review.pk,
        actor=customer,
        action="publish",
        reason_code="approved",
        reason="Approved.",
    )
    updated, _ = review_service.update(
        user=customer,
        review_id=review.pk,
        data={"rating_value": 3},
        idempotency_key="partial-review-update",
    )
    assert updated.review_title == "Useful"
    assert updated.review_body == "Good explanation."
    assert updated.review_status == "pending_moderation"


def test_customer_cannot_read_or_update_another_customers_review(customer, resource, review_service):
    review, _ = review_service.submit(
        user=customer, resource_id=resource.pk, rating=5, idempotency_key="owner-review"
    )
    other = create_verified_user(email=f"other-reviewer-{uuid.uuid4().hex}@example.com")
    with pytest.raises(DomainError) as exc:
        review_service.update(
            user=other,
            review_id=review.pk,
            data={"rating_value": 1},
            idempotency_key="cross-user-update",
        )
    assert exc.value.code == "NOT_FOUND"


def test_remove_and_report_preserve_history_without_auto_hiding(customer, resource, review_service):
    review, _ = review_service.submit(
        user=customer,
        resource_id=resource.pk,
        rating=4,
        idempotency_key="rating-remove",
    )
    report, created = review_service.report(
        reporter=create_verified_user(email=f"reporter-{uuid.uuid4().hex}@example.com"),
        review_id=review.pk,
        reason="spam",
    )
    assert created
    duplicate, created = review_service.report(
        reporter=report.reporter, review_id=review.pk, reason="spam"
    )
    assert not created and duplicate.pk == report.pk
    assert review.review_status == "published"
    review_service.remove(user=customer, review_id=review.pk)
    review.refresh_from_db()
    assert review.review_status == "removed"
    assert ReviewReport.objects.count() == 1
    assert RatingAggregationService().public_data(resource.pk)["total_ratings"] == 0


def test_public_review_identity_is_anonymous_by_default(customer, resource, review_service):
    review, _ = review_service.submit(
        user=customer, resource_id=resource.pk, rating=5, idempotency_key="privacy"
    )
    data = ReviewPublicSerializer(review).data
    assert data["author_display_label"] == "Anonymous customer"
    assert "email" not in data
    assert "author_id" not in data


def test_public_profile_name_requires_module04_privacy(customer, resource, review_service):
    from apps.users.models import ProfilePrivacySetting, UserProfile

    profile = UserProfile.objects.create(
        user=customer, display_name="Public Learner", visibility="public"
    )
    ProfilePrivacySetting.objects.create(
        user=customer,
        profile_visibility="public",
        is_discoverable=True,
        show_display_name=True,
    )
    review, _ = review_service.submit(
        user=customer, resource_id=resource.pk, rating=5, idempotency_key="privacy-enabled"
    )
    assert ReviewPublicSerializer(review).data["author_display_label"] == profile.display_name


def test_review_body_rejects_html_and_contact_details(customer, resource, review_service):
    for body in ("<script>alert(1)</script>", "contact me at learner@example.com"):
        with pytest.raises(DomainError):
            review_service.submit(
                user=customer,
                resource_id=resource.pk,
                rating=4,
                body=body,
                idempotency_key=f"unsafe-{uuid.uuid4()}",
            )


def test_real_eligibility_denies_without_authoritative_access(customer, resource):
    result = RatingEligibilityService().check(user=customer, resource_id=resource.pk)
    assert not result["allowed"]


@pytest.mark.django_db
def test_purchase_eligibility_checks_entitlement_commerce_and_captured_payment(
    customer, resource, settings
):
    from apps.creators.models import CreatorProfile

    settings.COMMERCE_CHECKOUT_ENABLED = True
    settings.COMMERCE_SUPPORTED_CURRENCIES = ("TZS",)
    owner = CreatorProfile.objects.get(pk=resource.owner_id)
    owner.verification_status = "verified"
    owner.application_status = "approved"
    owner.operational_status = "active"
    owner.save(
        update_fields=(
            "verification_status",
            "application_status",
            "operational_status",
            "updated_at",
        )
    )
    resource.pricing_mode = "paid"
    resource.proposed_price_amount = Decimal("1250.00")
    resource.currency = "TZS"
    resource.save(update_fields=("pricing_mode", "proposed_price_amount", "currency", "updated_at"))
    session = CheckoutService().create(
        customer=customer,
        resource_reference=resource.pk,
        idempotency_key=f"ratings-checkout-{uuid.uuid4()}",
    )
    now = timezone.now()
    order = Order.objects.create(
        order_reference=f"ORD-{uuid.uuid4().hex[:20]}",
        customer=customer,
        checkout_session=session,
        quote=session.quote,
        currency=session.quote.currency,
        subtotal_amount=session.quote.subtotal_amount,
        discount_amount=session.quote.discount_amount,
        total_amount=session.quote.total_amount,
        status="paid",
        customer_snapshot={},
        paid_at=now,
    )
    item = OrderItem.objects.create(
        order=order,
        line_reference=f"LINE-{uuid.uuid4().hex[:18]}",
        line_type="resource",
        resource_reference=resource.pk,
        resource_version_reference=resource.current_published_version_id,
        quantity=1,
        resource_title_snapshot=resource.title,
        resource_type_snapshot=resource.resource_type.code,
        owner_type_snapshot=resource.owner_type,
        owner_reference=resource.owner_id,
        creator_reference=resource.primary_creator_profile_id,
        creator_display_name_snapshot="Ratings Creator",
        original_unit_price=session.quote.subtotal_amount,
        discount_amount=session.quote.discount_amount,
        final_unit_price=session.quote.total_amount,
        line_subtotal=session.quote.total_amount,
        currency=session.quote.currency,
        pricing_snapshot=session.quote.pricing_snapshot,
    )

    provider = PaymentProvider.objects.create(
        code=f"ratings-{uuid.uuid4().hex[:10]}",
        display_name="Test provider",
        adapter_code="test-only",
        environment="sandbox",
    )
    account = ProviderAccount.objects.create(
        provider=provider,
        account_code="ratings",
        account_label="Ratings test",
        merchant_reference="ratings-test",
        environment="sandbox",
    )
    method = PaymentMethodDefinition.objects.create(
        provider_account=account,
        method_code="ratings_test",
        display_name="Ratings test",
    )
    attempt_reference = f"PAY-{uuid.uuid4().hex[:24]}"
    attempt = PaymentAttempt.objects.create(
        public_reference=attempt_reference,
        order_reference=order.order_reference,
        customer_reference=customer.pk,
        provider_account=account,
        payment_method=method,
        attempt_sequence=1,
        amount=order.total_amount,
        currency=order.currency,
        status="captured",
        idempotency_key=f"ratings-payment-{uuid.uuid4()}",
        provider_transaction_reference=f"txn-{uuid.uuid4().hex}",
        captured_at=timezone.now(),
    )
    OrderPaymentReference.objects.create(
        order=order,
        payment_attempt_reference=attempt_reference,
        attempt_sequence=1,
        reference_status="captured",
        initiated_at=timezone.now(),
    )
    entitlement = Entitlement.objects.create(
        owner=customer,
        resource_id=resource.pk,
        resource_version_id=resource.current_published_version_id,
        source_order_id=order.pk,
        source_order_item_id=item.pk,
        source_order_reference=order.order_reference,
        source_order_item_reference=item.line_reference,
        source_payment_attempt_reference=attempt_reference,
        grant_source="purchase",
        scope_type="account",
        scope_reference_id=customer.pk,
        status="active",
        valid_from=now - timedelta(minutes=1),
        granted_at=now,
    )
    EntitlementPermission.objects.create(entitlement=entitlement, access_type="read")
    FeatureFlag.objects.create(
        name="Entitlements",
        key="entitlements.enabled",
        is_enabled=True,
        rollout_percentage=100,
        default_value=False,
    )
    cache.clear()

    result = RatingEligibilityService().check(user=customer, resource_id=resource.pk)
    assert result["allowed"]
    assert result["eligibility_type"] == "verified_purchase"
    assert result["entitlement_reference"] == entitlement.pk
    assert result["source_order_item_reference"] == item.pk

    attempt.status = "failed"
    attempt.save(update_fields=("status", "updated_at"))
    denied = RatingEligibilityService().check(user=customer, resource_id=resource.pk)
    assert not denied["allowed"]
    assert denied["reason_code"] == "QUALIFYING_INTERACTION_NOT_CONFIRMED"


def test_self_review_is_rejected(customer, resource, review_service):
    from apps.creators.models import CreatorProfile

    creator = CreatorProfile.objects.get(pk=resource.owner_id)
    creator.user = customer
    creator.save(update_fields=("user",))
    with pytest.raises(PermissionDenied):
        RatingIntegrityService().assert_not_self_review(user=customer, resource_id=resource.pk)


def test_aggregate_uses_published_only_and_rounds_consistently(customer, resource):
    for number, rating, status in ((1, 4, "published"), (2, 5, "published"), (3, 1, "pending_moderation")):
        author = customer if number == 1 else create_verified_user(
            email=f"aggregate-{uuid.uuid4().hex}@example.com"
        )
        review = ResourceReview.objects.create(
            resource_id=resource.pk,
            resource_version_id=resource.current_published_version_id,
            author=author,
            rating_value=rating,
            eligibility_type="verified_purchase",
            review_status=status,
        )
        ReviewEligibilityRecord.objects.create(
            review=review,
            user=author,
            resource_id=resource.pk,
            eligibility_type="verified_purchase",
            entitlement_reference=uuid.uuid4(),
            source_order_item_reference=uuid.uuid4(),
        )
    summary = RatingAggregationService().recalculate(resource.pk)
    assert summary.average_rating == 4.5
    assert summary.total_eligible_ratings == 2
    assert summary.rating_1_count == 0
    assert summary.rating_4_count == 1
    assert summary.rating_5_count == 1


@pytest.mark.django_db
def test_client_cannot_supply_verified_or_moderation_fields():
    serializer = ReviewSubmitSerializer(
        data={
            "rating_value": 5,
            "verified_purchase": True,
            "review_status": "published",
        }
    )
    assert not serializer.is_valid()
    assert "verified_purchase" in serializer.errors


@pytest.mark.django_db
def test_public_resource_detail_includes_rating_summary(api_client, customer, resource, review_service):
    review_service.submit(
        user=customer, resource_id=resource.pk, rating=5, idempotency_key="detail-summary"
    )
    response = api_client.get(f"/api/v1/resources/{resource.pk}/")
    assert response.status_code == 200
    summary = response.json()["data"]["rating_summary"]
    assert summary["average_rating"] == "5.00"
    assert summary["total_ratings"] == 1


@pytest.mark.django_db
def test_customer_review_submission_requires_authentication(api_client, resource):
    response = api_client.post(
        f"/api/v1/me/resources/{resource.pk}/reviews/",
        {"rating_value": 5, "idempotency_key": "anon-review"},
        format="json",
    )
    assert response.status_code == 401
