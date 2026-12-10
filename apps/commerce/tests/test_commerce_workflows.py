import uuid
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.commerce.models import CommerceOutboxEvent, Order
from apps.commerce.services.checkout_service import CheckoutService
from apps.commerce.services.order_creation_service import OrderCreationService
from apps.commerce.services.order_status_service import OrderStatusService
from apps.common.exceptions import DomainConflictError, DomainError
from apps.creators.models import CreatorProfile
from apps.identity.models import User
from apps.resources.models import Resource, ResourceTypeDefinition, ResourceVersion


@pytest.fixture(autouse=True)
def enable_checkout(settings):
    settings.COMMERCE_CHECKOUT_ENABLED = True


@pytest.fixture
def commerce_customer(db):
    return User.objects.create_user(
        email=f"shopper-{uuid.uuid4().hex}@example.com",
        password="Test-password-123",
        account_status="active",
        is_verified=True,
    )


@pytest.fixture
def paid_resource(db):
    creator_user = User.objects.create_user(
        email=f"creator-{uuid.uuid4().hex}@example.com",
        password="Test-password-123",
        account_status="active",
        is_verified=True,
    )
    creator = CreatorProfile.objects.create(
        user=creator_user,
        public_creator_name="Historical Creator",
        verification_status="verified",
        application_status="approved",
        operational_status="active",
    )
    resource_type, _ = ResourceTypeDefinition.objects.get_or_create(
        code="ebook", defaults={"name": "Ebook"}
    )
    resource = Resource.objects.create(
        owner_type="creator",
        owner_id=creator.id,
        primary_creator_profile_id=creator.id,
        resource_type=resource_type,
        title="Purchase-time Title",
        slug=f"purchase-time-{uuid.uuid4().hex}",
        pricing_mode="paid",
        proposed_price_amount=Decimal("1250.00"),
        currency="TZS",
        lifecycle_status="published",
        visibility_status="public",
    )
    version = ResourceVersion.objects.create(
        resource=resource,
        version_number=1,
        title_snapshot="Purchase-time Title",
        pricing_snapshot={"amount": "1250.00", "currency": "TZS"},
        version_status="published",
        published_at=timezone.now(),
    )
    resource.current_published_version = version
    resource.save(update_fields=("current_published_version", "updated_at"))
    return resource, creator, version


@pytest.mark.django_db
def test_checkout_idempotency_and_order_snapshots(
    commerce_customer, paid_resource, settings
):
    settings.COMMERCE_SUPPORTED_CURRENCIES = ("TZS",)
    resource, creator, version = paid_resource
    checkout_service = CheckoutService()
    session = checkout_service.create(
        customer=commerce_customer,
        resource_reference=resource.id,
        idempotency_key="same-request",
    )
    repeated = checkout_service.create(
        customer=commerce_customer,
        resource_reference=resource.id,
        idempotency_key="same-request",
    )
    assert repeated.pk == session.pk
    assert session.quote.total_amount == Decimal("1250.00")

    resource.title = "Changed after quote"
    resource.save(update_fields=("title", "normalized_title", "slug", "updated_at"))
    order = OrderCreationService().confirm(
        customer=commerce_customer, session_reference=session.public_reference
    )
    item = order.items.get()

    assert order.status == "pending_payment"
    assert order.total_amount == Decimal("1250.00")
    assert item.resource_title_snapshot == "Purchase-time Title"
    assert item.resource_version_reference == version.id
    assert item.creator_reference == creator.id
    assert item.creator_display_name_snapshot == "Historical Creator"
    assert item.commission_policy_reference == ""
    assert item.commission_policy_snapshot["status"] == "unresolved"
    assert CommerceOutboxEvent.objects.filter(order=order).count() == 3
    assert OrderCreationService().confirm(
        customer=commerce_customer, session_reference=session.public_reference
    ).pk == order.pk
    assert Order.objects.count() == 1


@pytest.mark.django_db
def test_changed_price_requires_new_quote(commerce_customer, paid_resource, settings):
    settings.COMMERCE_SUPPORTED_CURRENCIES = ("TZS",)
    resource, _, _ = paid_resource
    session = CheckoutService().create(
        customer=commerce_customer,
        resource_reference=resource.id,
        idempotency_key="price-check",
    )
    same_quote_session = CheckoutService().refresh_quote(
        customer=commerce_customer, session_reference=session.public_reference
    )
    assert same_quote_session.quote_id == session.quote_id
    resource.proposed_price_amount = Decimal("1400.00")
    resource.save(update_fields=("proposed_price_amount", "updated_at"))
    with pytest.raises(DomainConflictError):
        OrderCreationService().confirm(
            customer=commerce_customer, session_reference=session.public_reference
        )
    session.refresh_from_db()
    session = CheckoutService().refresh_quote(
        customer=commerce_customer, session_reference=session.public_reference
    )
    order = OrderCreationService().confirm(
        customer=commerce_customer, session_reference=session.public_reference
    )
    assert order.total_amount == Decimal("1400.00")


@pytest.mark.django_db
def test_checkout_feature_flag_fails_closed(commerce_customer, paid_resource, settings):
    settings.COMMERCE_CHECKOUT_ENABLED = False
    resource, _, _ = paid_resource
    with pytest.raises(DomainError) as error:
        CheckoutService().create(
            customer=commerce_customer,
            resource_reference=resource.id,
            idempotency_key="disabled-checkout",
        )
    assert error.value.code == "CHECKOUT_DISABLED"


@pytest.mark.django_db
def test_unpublished_resource_fails_closed(commerce_customer, paid_resource, settings):
    settings.COMMERCE_SUPPORTED_CURRENCIES = ("TZS",)
    resource, _, _ = paid_resource
    resource.lifecycle_status = "suspended"
    resource.visibility_status = "restricted"
    resource.save(update_fields=("lifecycle_status", "visibility_status", "updated_at"))
    with pytest.raises(DomainError) as error:
        CheckoutService().create(
            customer=commerce_customer,
            resource_reference=resource.id,
            idempotency_key="suspended-resource",
        )
    assert error.value.code == "RESOURCE_NOT_PURCHASABLE"


@pytest.mark.django_db
def test_verified_captured_event_is_idempotent(commerce_customer, paid_resource, settings):
    settings.COMMERCE_SUPPORTED_CURRENCIES = ("TZS",)
    resource, _, _ = paid_resource
    session = CheckoutService().create(
        customer=commerce_customer,
        resource_reference=resource.id,
        idempotency_key="payment-flow",
    )
    order = OrderCreationService().confirm(
        customer=commerce_customer, session_reference=session.public_reference
    )
    attempt = OrderStatusService().record_payment_attempt(
        order_reference=order.order_reference,
        payment_attempt_reference="PAYMENT-TRUSTED-001",
    )
    event = {
        "event_id": uuid.uuid4(),
        "event_type": "payment.captured",
        "order_reference": order.order_reference,
        "payment_attempt_reference": attempt.payment_attempt_reference,
        "amount": "1250.00",
        "currency": "TZS",
        "occurred_at": timezone.now(),
    }
    first = OrderStatusService().process_verified_payment_event(event)
    repeated = OrderStatusService().process_verified_payment_event(event)
    order.refresh_from_db()

    assert first.pk == repeated.pk
    assert first.outcome == "processed"
    assert order.status == "paid"
    assert order.outbox_events.filter(event_type="commerce.order.paid").count() == 1
    assert order.outbox_events.filter(event_type="commerce.order.failed").count() == 0


@pytest.mark.django_db
def test_captured_amount_mismatch_does_not_mark_order_paid(
    commerce_customer, paid_resource, settings
):
    settings.COMMERCE_SUPPORTED_CURRENCIES = ("TZS",)
    resource, _, _ = paid_resource
    session = CheckoutService().create(
        customer=commerce_customer,
        resource_reference=resource.id,
        idempotency_key="mismatch-flow",
    )
    order = OrderCreationService().confirm(
        customer=commerce_customer, session_reference=session.public_reference
    )
    attempt = OrderStatusService().record_payment_attempt(
        order_reference=order.order_reference,
        payment_attempt_reference="PAYMENT-TRUSTED-002",
    )
    result = OrderStatusService().process_verified_payment_event(
        {
            "event_id": uuid.uuid4(),
            "event_type": "payment.captured",
            "order_reference": order.order_reference,
            "payment_attempt_reference": attempt.payment_attempt_reference,
            "amount": "1.00",
            "currency": "TZS",
            "occurred_at": timezone.now(),
        }
    )
    order.refresh_from_db()
    assert result.outcome == "amount_mismatch"
    assert order.status == "pending_payment"
    assert order.reconciliation_required is True


@pytest.mark.django_db
def test_definitive_payment_failure_allows_one_sequenced_retry(
    commerce_customer, paid_resource, settings
):
    settings.COMMERCE_SUPPORTED_CURRENCIES = ("TZS",)
    resource, _, _ = paid_resource
    session = CheckoutService().create(
        customer=commerce_customer,
        resource_reference=resource.id,
        idempotency_key="retry-flow",
    )
    order = OrderCreationService().confirm(
        customer=commerce_customer, session_reference=session.public_reference
    )
    first_attempt = OrderStatusService().record_payment_attempt(
        order_reference=order.order_reference,
        payment_attempt_reference="PAYMENT-RETRY-001",
    )
    event = OrderStatusService().process_verified_payment_event(
        {
            "event_id": uuid.uuid4(),
            "event_type": "payment.failed",
            "order_reference": order.order_reference,
            "payment_attempt_reference": first_attempt.payment_attempt_reference,
            "currency": "TZS",
            "occurred_at": timezone.now(),
        }
    )
    order.refresh_from_db()
    assert event.outcome == "processed"
    assert order.status == "failed"
    assert order.outbox_events.filter(event_type="commerce.order.failed").count() == 1

    OrderStatusService().prepare_payment_retry(order_reference=order.order_reference)
    second_attempt = OrderStatusService().record_payment_attempt(
        order_reference=order.order_reference,
        payment_attempt_reference="PAYMENT-RETRY-002",
    )
    assert second_attempt.attempt_sequence == 2
    assert second_attempt.order.status == "pending_payment"


@pytest.mark.django_db
def test_customer_order_api_enforces_ownership_and_read_only_status(
    commerce_customer, paid_resource, settings
):
    settings.COMMERCE_SUPPORTED_CURRENCIES = ("TZS",)
    resource, _, _ = paid_resource
    bootstrap_rbac()
    grant_role(commerce_customer, "student_customer")
    client = APIClient()
    client.force_authenticate(commerce_customer)
    created = client.post(
        "/api/v1/commerce/checkout/",
        {
            "resource_reference": str(resource.id),
            "idempotency_key": "api-checkout",
        },
        format="json",
    )
    assert created.status_code == 201, created.content
    checkout_reference = created.json()["data"]["public_reference"]
    confirmation = client.post(
        f"/api/v1/commerce/checkout/{checkout_reference}/confirm/", {}, format="json"
    )
    assert confirmation.status_code == 201, confirmation.content
    order_reference = confirmation.json()["data"]["order_reference"]

    other = User.objects.create_user(
        email=f"other-{uuid.uuid4().hex}@example.com",
        password="Test-password-123",
        account_status="active",
        is_verified=True,
    )
    grant_role(other, "student_customer")
    client.force_authenticate(other)
    assert client.get(f"/api/v1/commerce/orders/{order_reference}/").status_code == 404
    assert (
        client.patch(
            f"/api/v1/commerce/orders/{order_reference}/",
            {"status": "paid"},
            format="json",
        ).status_code
        == 405
    )
