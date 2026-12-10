import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from rest_framework.test import APIClient

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.commerce.models import OrderPaymentReference
from apps.commerce.services.checkout_service import CheckoutService
from apps.commerce.services.order_creation_service import OrderCreationService
from apps.common.exceptions import DomainError
from apps.core.models import ConfigurationAuditEvent, FeatureFlag
from apps.creators.models import CreatorProfile
from apps.entitlements.models import (
    Entitlement,
    EntitlementEventInbox,
    EntitlementIntegrationException,
    LibraryEntry,
)
from apps.entitlements.services.access import EntitlementAccessService
from apps.entitlements.services.grants import EntitlementGrantService
from apps.entitlements.services.lifecycle import (
    EntitlementLifecycleService,
    EntitlementRefundService,
)
from apps.identity.models import User
from apps.media_management.models import MediaAsset, StorageObject
from apps.media_management.services import MediaDeliveryService
from apps.payments.models import (
    PaymentAttempt,
    PaymentEventOutbox,
    PaymentMethodDefinition,
    PaymentProvider,
    ProviderAccount,
    Refund,
)
from apps.resources.models import (
    Resource,
    ResourceMediaReference,
    ResourceTypeDefinition,
    ResourceVersion,
)


@pytest.fixture
def paid_purchase(db, settings):
    settings.COMMERCE_CHECKOUT_ENABLED = True
    settings.COMMERCE_SUPPORTED_CURRENCIES = ("TZS",)
    customer = User.objects.create_user(
        email=f"entitlement-{uuid.uuid4().hex}@example.com",
        password="Test-password-123",
        account_status="active",
        is_verified=True,
    )
    creator_user = User.objects.create_user(
        email=f"creator-{uuid.uuid4().hex}@example.com",
        password="Test-password-123",
        account_status="active",
        is_verified=True,
    )
    creator = CreatorProfile.objects.create(
        user=creator_user,
        public_creator_name="Entitlement Test Creator",
        verification_status="verified",
        application_status="approved",
        operational_status="active",
    )
    resource_type, _ = ResourceTypeDefinition.objects.get_or_create(
        code="entitlement-ebook", defaults={"name": "Ebook"}
    )
    resource = Resource.objects.create(
        owner_type="creator",
        owner_id=creator.pk,
        primary_creator_profile_id=creator.pk,
        resource_type=resource_type,
        title="Entitlement Test Book",
        slug=f"entitlement-{uuid.uuid4().hex}",
        pricing_mode="paid",
        proposed_price_amount=Decimal("1250.00"),
        currency="TZS",
        lifecycle_status="published",
        visibility_status="public",
    )
    version = ResourceVersion.objects.create(
        resource=resource,
        version_number=1,
        title_snapshot=resource.title,
        version_status="published",
        published_at=timezone.now(),
    )
    resource.current_published_version = version
    resource.save(update_fields=("current_published_version", "updated_at"))
    session = CheckoutService().create(
        customer=customer,
        resource_reference=resource.pk,
        idempotency_key=f"checkout-{uuid.uuid4().hex}",
    )
    order = OrderCreationService().confirm(
        customer=customer, session_reference=session.public_reference
    )
    order.status = "paid"
    order.paid_at = timezone.now()
    order.save(update_fields=("status", "paid_at", "updated_at"))
    item = order.items.get()
    attempt_reference = f"PAY-{uuid.uuid4().hex[:24]}"
    OrderPaymentReference.objects.create(
        order=order,
        payment_attempt_reference=attempt_reference,
        attempt_sequence=1,
        reference_status="captured",
        initiated_at=timezone.now(),
    )
    provider = PaymentProvider.objects.create(
        code=f"test-{uuid.uuid4().hex[:12]}",
        display_name="Internal test",
        adapter_code="test-only",
        environment="sandbox",
    )
    account = ProviderAccount.objects.create(
        provider=provider,
        account_code="test",
        account_label="Test",
        merchant_reference="merchant-test",
        environment="sandbox",
    )
    method = PaymentMethodDefinition.objects.create(
        provider_account=account,
        method_code="mobile_money",
        display_name="Mobile money",
    )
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
        idempotency_key=f"payment-{uuid.uuid4().hex}",
        provider_transaction_reference=f"txn-{uuid.uuid4().hex}",
        captured_at=timezone.now(),
    )
    event_id = uuid.uuid4()
    payload = {
        "event_id": str(event_id),
        "event_type": "payment.captured",
        "payment_attempt_reference": attempt.public_reference,
        "provider_transaction_reference": attempt.provider_transaction_reference,
        "order_reference": order.order_reference,
        "customer_reference": str(customer.pk),
        "amount": str(order.total_amount),
        "currency": order.currency,
        "occurred_at": timezone.now().isoformat(),
        "verified_source": "provider_webhook",
        "correlation_id": "entitlement-test",
    }
    outbox = PaymentEventOutbox.objects.create(
        event_id=event_id,
        event_type="payment.captured",
        idempotency_key=f"payment-event-{event_id}",
        aggregate_reference=attempt.public_reference,
        payload=payload,
        available_at=timezone.now(),
    )
    FeatureFlag.objects.create(
        name="Entitlements",
        key="entitlements.enabled",
        is_enabled=True,
        rollout_percentage=100,
        default_value=False,
    )
    cache.clear()
    return {
        "user": customer,
        "other_user": User.objects.create_user(
            email=f"other-{uuid.uuid4().hex}@example.com",
            password="Test-password-123",
            account_status="active",
            is_verified=True,
        ),
        "resource": resource,
        "version": version,
        "order": order,
        "item": item,
        "attempt": attempt,
        "outbox": outbox,
    }


@pytest.mark.django_db
def test_verified_capture_grants_once_and_projects_library(paid_purchase):
    event_id = paid_purchase["outbox"].event_id
    service = EntitlementGrantService()
    first = service.process_payment_event(event_id)
    second = service.process_payment_event(event_id)

    assert first["processing_status"] == "processed"
    assert second["processing_status"] == "processed"
    assert Entitlement.objects.filter(source_order_item_id=paid_purchase["item"].pk).count() == 1
    entitlement = Entitlement.objects.get()
    assert entitlement.permissions.filter(access_type="read", enabled=True).exists()
    assert not entitlement.permissions.filter(access_type="download").exists()
    assert LibraryEntry.objects.filter(entitlement=entitlement, owner=paid_purchase["user"]).exists()
    assert EntitlementEventInbox.objects.get().processing_status == "processed"


@pytest.mark.django_db
def test_access_is_scoped_permission_specific_and_live_resource_checked(paid_purchase):
    EntitlementGrantService().process_payment_event(paid_purchase["outbox"].event_id)
    entitlement = Entitlement.objects.get()
    service = EntitlementAccessService()
    allowed = service.check_access(
        user=paid_purchase["user"],
        resource_id=paid_purchase["resource"].pk,
        access_type="read",
    )
    denied = service.check_access(
        user=paid_purchase["user"],
        resource_id=paid_purchase["resource"].pk,
        access_type="download",
    )
    cross_user = service.check_access(
        user=paid_purchase["other_user"],
        resource_id=paid_purchase["resource"].pk,
        access_type="read",
    )
    assert allowed["allowed"]
    assert denied["reason_code"] == "ACCESS_TYPE_NOT_ALLOWED"
    assert cross_user["allowed"] is False

    EntitlementLifecycleService().transition(
        entitlement_id=entitlement.pk,
        action="suspend",
        reason_code="support_review",
        reason="Temporary investigation.",
    )
    suspended = service.check_access(
        user=paid_purchase["user"],
        resource_id=paid_purchase["resource"].pk,
        access_type="read",
    )
    assert suspended["reason_code"] == "ENTITLEMENT_SUSPENDED"
    assert ConfigurationAuditEvent.objects.filter(
        action="entitlements.access.denied"
    ).exists()


@pytest.mark.django_db
def test_resource_restriction_denies_without_deleting_purchase_history(paid_purchase):
    EntitlementGrantService().process_payment_event(paid_purchase["outbox"].event_id)
    paid_purchase["resource"].lifecycle_status = "suspended"
    paid_purchase["resource"].visibility_status = "restricted"
    paid_purchase["resource"].save(update_fields=("lifecycle_status", "visibility_status", "updated_at"))

    result = EntitlementAccessService().check_access(
        user=paid_purchase["user"],
        resource_id=paid_purchase["resource"].pk,
        access_type="read",
    )
    assert result["reason_code"] == "RESOURCE_NOT_AVAILABLE"
    assert Entitlement.objects.count() == 1
    assert LibraryEntry.objects.count() == 1


@pytest.mark.django_db
def test_non_capture_event_cannot_grant_access(paid_purchase):
    event_id = uuid.uuid4()
    payload = {**paid_purchase["outbox"].payload, "event_id": str(event_id), "event_type": "payment.pending"}
    PaymentEventOutbox.objects.create(
        event_id=event_id,
        event_type="payment.pending",
        idempotency_key=f"pending-{event_id}",
        aggregate_reference=paid_purchase["attempt"].public_reference,
        payload=payload,
        available_at=timezone.now(),
    )
    with pytest.raises(DomainError):
        EntitlementGrantService().process_payment_event(event_id)
    assert Entitlement.objects.count() == 0


@pytest.mark.parametrize("attempt_status", ("pending", "failed", "expired"))
@pytest.mark.django_db
def test_unsettled_attempt_cannot_grant_even_with_capture_event(attempt_status, paid_purchase):
    PaymentAttempt.objects.filter(pk=paid_purchase["attempt"].pk).update(status=attempt_status)
    result = EntitlementGrantService().process_payment_event(paid_purchase["outbox"].event_id)
    assert result["processing_status"] == "rejected"
    assert Entitlement.objects.count() == 0
    assert EntitlementEventInbox.objects.get().processing_status == "rejected"


@pytest.mark.django_db
def test_conflicting_duplicate_event_is_quarantined(paid_purchase):
    service = EntitlementGrantService()
    event = paid_purchase["outbox"]
    service.process_payment_event(event.event_id)
    event.payload["unexpected"] = "conflicting"
    event.save(update_fields=("payload",))
    result = service.process_payment_event(event.event_id)
    assert result["processing_status"] == "integrity_conflict"
    assert Entitlement.objects.count() == 1
    assert EntitlementIntegrationException.objects.filter(
        exception_type="duplicate_event_payload_conflict"
    ).exists()


@pytest.mark.django_db
def test_expiry_is_checked_synchronously(paid_purchase):
    EntitlementGrantService().process_payment_event(paid_purchase["outbox"].event_id)
    entitlement = Entitlement.objects.get()
    Entitlement.objects.filter(pk=entitlement.pk).update(
        valid_from=timezone.now() - timedelta(days=2),
        valid_until=timezone.now() - timedelta(days=1),
    )
    result = EntitlementAccessService().check_access(
        user=paid_purchase["user"],
        resource_id=paid_purchase["resource"].pk,
        access_type="read",
    )
    assert result["reason_code"] == "ENTITLEMENT_EXPIRED"


@pytest.mark.django_db
def test_confirmed_refund_defaults_to_manual_review(paid_purchase):
    EntitlementGrantService().process_payment_event(paid_purchase["outbox"].event_id)
    attempt = paid_purchase["attempt"]
    refund_ref = f"RFD-{uuid.uuid4().hex[:20]}"
    now = timezone.now()
    refund = Refund.objects.create(
        refund_reference=refund_ref,
        payment_attempt=attempt,
        order_reference=paid_purchase["order"].order_reference,
        requested_amount=attempt.amount,
        approved_amount=attempt.amount,
        completed_amount=attempt.amount,
        currency=attempt.currency,
        refund_type="full",
        status="completed",
        reason_code="test",
        idempotency_key=f"refund-{uuid.uuid4().hex}",
        requester_reference=paid_purchase["user"].pk,
        requested_at=now,
        completed_at=now,
    )
    event_id = uuid.uuid4()
    payload = {
        "event_id": str(event_id),
        "event_type": "payment.refund_completed",
        "payment_attempt_reference": attempt.public_reference,
        "provider_transaction_reference": attempt.provider_transaction_reference,
        "order_reference": refund.order_reference,
        "customer_reference": str(attempt.customer_reference),
        "amount": str(refund.completed_amount),
        "currency": refund.currency,
        "occurred_at": now.isoformat(),
        "verified_source": "provider_webhook",
        "correlation_id": "",
    }
    PaymentEventOutbox.objects.create(
        event_id=event_id,
        event_type="refund.completed",
        idempotency_key=f"refund-event-{event_id}",
        aggregate_reference=refund_ref,
        payload=payload,
        available_at=now,
    )
    result = EntitlementRefundService().process_payment_event(event_id)
    assert result["processing_status"] == "processed"
    assert Entitlement.objects.get().status == "active"
    assert EntitlementIntegrationException.objects.filter(
        exception_type="refund_policy_requires_review"
    ).exists()


@pytest.mark.django_db
def test_customer_library_is_owner_scoped_and_access_api_uses_rbac(paid_purchase):
    EntitlementGrantService().process_payment_event(paid_purchase["outbox"].event_id)
    bootstrap_rbac()
    grant_role(paid_purchase["user"], "student_customer")
    grant_role(paid_purchase["other_user"], "student_customer")
    cache.clear()

    owner_client = APIClient()
    owner_client.force_authenticate(user=paid_purchase["user"])
    library = owner_client.get("/api/v1/me/library/")
    assert library.status_code == 200
    entry = LibraryEntry.objects.get(owner=paid_purchase["user"])
    access = owner_client.post(
        f"/api/v1/resources/{paid_purchase['resource'].pk}/access-check/",
        {"access_type": "read"},
        format="json",
    )
    assert access.status_code == 200
    assert access.json()["data"]["allowed"] is True

    other_client = APIClient()
    other_client.force_authenticate(user=paid_purchase["other_user"])
    hidden = other_client.get(f"/api/v1/me/library/{entry.pk}/")
    assert hidden.status_code == 404
    forbidden_admin = owner_client.get("/api/v1/admin/entitlements/")
    assert forbidden_admin.status_code == 403


@pytest.mark.django_db
def test_internal_payment_event_endpoint_requires_service_authentication(paid_purchase):
    response = APIClient().post(
        "/api/v1/internal/entitlements/events/payment-captured/",
        {"event_id": str(paid_purchase["outbox"].event_id)},
        format="json",
    )
    assert response.status_code == 403


@pytest.mark.django_db
def test_media_delivery_rechecks_entitlement_and_never_returns_storage_path(paid_purchase):
    EntitlementGrantService().process_payment_event(paid_purchase["outbox"].event_id)
    entitlement = Entitlement.objects.get()
    asset = MediaAsset.objects.create(
        owner_type="resource",
        owner_reference=paid_purchase["resource"].pk,
        asset_type="ebook",
        original_filename="book.pdf",
        display_filename="book.pdf",
        detected_mime_type="application/pdf",
        file_extension="pdf",
        file_size_bytes=42,
        checksum_value="test-checksum",
        lifecycle_status="ready",
        security_status="clean",
        processing_status="completed",
    )
    ResourceMediaReference.objects.create(
        resource_version=paid_purchase["version"],
        media_asset_id=asset.pk,
        media_role="main_content",
    )
    storage_object = StorageObject.objects.create(
        media_asset=asset,
        private_object_key=f"private/{uuid.uuid4().hex}.pdf",
        object_role="original",
        size_bytes=42,
    )
    asset.primary_storage_object_id = storage_object.pk
    asset.save(update_fields=("primary_storage_object_id", "updated_at"))
    delivery = MediaDeliveryService()

    with pytest.raises(PermissionDenied):
        delivery.issue_access(paid_purchase["user"], asset, role="original")

    entitlement.permissions.create(access_type="download", enabled=True)
    response = delivery.issue_access(paid_purchase["user"], asset, role="original")
    assert "private/" not in str(response)
    resolved_asset, resolved_object = delivery.resolve_token(
        response["token"], user=paid_purchase["user"]
    )
    assert resolved_asset.pk == asset.pk
    assert resolved_object.pk == storage_object.pk

    EntitlementLifecycleService().transition(
        entitlement_id=entitlement.pk,
        action="suspend",
        reason_code="rights_review",
        reason="Suspend protected delivery.",
    )
    with pytest.raises(PermissionDenied):
        delivery.resolve_token(response["token"], user=paid_purchase["user"])
