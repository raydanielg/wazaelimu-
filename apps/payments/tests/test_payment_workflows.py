import json
import uuid
from decimal import Decimal

import pytest
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.commerce.services.checkout_service import CheckoutService
from apps.commerce.services.order_creation_service import OrderCreationService
from apps.creators.models import CreatorProfile
from apps.identity.models import User
from apps.payments.adapters.base import (
    AdapterCapabilities,
    BaseProviderAdapter,
    WebhookVerification,
)
from apps.payments.adapters.registry import provider_adapter_registry
from apps.payments.exceptions import PaymentProviderTimeout
from apps.payments.models import (
    PaymentAttempt,
    PaymentEventOutbox,
    PaymentMethodDefinition,
    PaymentProvider,
    ProviderAccount,
    WebhookEvent,
)
from apps.payments.services.payment_initiation_service import PaymentInitiationService
from apps.payments.services.payment_status_service import PaymentStatusService
from apps.payments.services.refund_service import RefundService
from apps.payments.services.webhook_ingestion_service import WebhookIngestionService
from apps.payments.services.webhook_processing_service import WebhookProcessingService


class TestAdapter(BaseProviderAdapter):
    adapter_code = "test-adapter"
    capabilities = AdapterCapabilities(
        payment_initiation_supported=True,
        webhook_supported=True,
        status_inquiry_supported=True,
        full_refund_supported=True,
        partial_refund_supported=True,
        supported_currencies=("TZS",),
        supported_payment_methods=("mobile_money",),
    )

    def create_payment(self, *, attempt, account, secret_resolver):
        assert PaymentAttempt.objects.filter(pk=attempt.pk).exists()
        return {
            "status": "pending",
            "provider_transaction_reference": f"provider-{attempt.attempt_sequence}",
            "customer_action": {
                "type": "ussd",
                "url": "https://payments.example.test/authorize",
                "secret": "never-persist",
            },
        }

    def verify_webhook(self, *, raw_body, headers, account, secret_resolver):
        payload = json.loads(raw_body)
        occurred_at = parse_datetime(payload["occurred_at"])
        return WebhookVerification(
            signature_valid=headers.get("X-Test-Signature") == "valid",
            timestamp_valid=abs((timezone.now() - occurred_at).total_seconds()) <= 300,
            merchant_reference=payload.get("merchant_reference", ""),
            provider_event_id=payload.get("event_id", ""),
            occurred_at=occurred_at,
            replay_check_passed=True,
        )

    def normalize_webhook_event(self, *, raw_body, headers, account, verification):
        payload = json.loads(raw_body)
        payload["provider_event_id"] = payload["event_id"]
        return payload

    def query_payment_status(self, *, attempt, account, secret_resolver):
        return {
            "status": "pending",
            "amount": str(attempt.amount),
            "currency": attempt.currency,
            "merchant_reference": account.merchant_reference,
            "occurred_at": timezone.now(),
        }


@pytest.fixture(autouse=True)
def payment_test_settings(settings):
    settings.COMMERCE_CHECKOUT_ENABLED = True
    settings.COMMERCE_SUPPORTED_CURRENCIES = ("TZS",)
    settings.PAYMENTS_ENVIRONMENT = "sandbox"
    settings.PAYMENTS_STATUS_INQUIRY_MIN_INTERVAL_SECONDS = 5


@pytest.fixture
def customer(db):
    return User.objects.create_user(
        email=f"payment-{uuid.uuid4().hex}@example.com",
        password="Test-password-123",
        account_status="active",
        is_verified=True,
    )


@pytest.fixture
def order(customer):
    creator_user = User.objects.create_user(
        email=f"creator-{uuid.uuid4().hex}@example.com",
        password="Test-password-123",
        account_status="active",
        is_verified=True,
    )
    creator = CreatorProfile.objects.create(
        user=creator_user,
        public_creator_name="Payments Test Creator",
        verification_status="verified",
        application_status="approved",
        operational_status="active",
    )
    from apps.resources.models import Resource, ResourceTypeDefinition, ResourceVersion

    resource_type, _ = ResourceTypeDefinition.objects.get_or_create(
        code="ebook", defaults={"name": "Ebook"}
    )
    resource = Resource.objects.create(
        owner_type="creator",
        owner_id=creator.id,
        primary_creator_profile_id=creator.id,
        resource_type=resource_type,
        title="Payment test resource",
        slug=f"payment-test-{uuid.uuid4().hex}",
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
        pricing_snapshot={"amount": "1250.00", "currency": "TZS"},
        version_status="published",
        published_at=timezone.now(),
    )
    resource.current_published_version = version
    resource.save(update_fields=("current_published_version", "updated_at"))
    session = CheckoutService().create(
        customer=customer,
        resource_reference=resource.id,
        idempotency_key=f"payment-order-{uuid.uuid4().hex}",
    )
    return OrderCreationService().confirm(
        customer=customer, session_reference=session.public_reference
    )


@pytest.fixture
def provider_method(db):
    provider = PaymentProvider.objects.create(
        code="test-provider",
        display_name="Test Provider",
        adapter_code=TestAdapter.adapter_code,
        environment="sandbox",
        status="enabled",
        supported_currencies=["TZS"],
    )
    account = ProviderAccount.objects.create(
        provider=provider,
        account_code="sandbox",
        account_label="Test merchant",
        merchant_reference="merchant-test",
        environment="sandbox",
        status="active",
        last_verified_at=timezone.now(),
    )
    method = PaymentMethodDefinition.objects.create(
        provider_account=account,
        method_code="mobile_money",
        display_name="Mobile money",
        status="active",
        currency_codes=["TZS"],
        customer_action_type="ussd",
    )
    provider_adapter_registry.register(TestAdapter.adapter_code, TestAdapter())
    yield method
    provider_adapter_registry.unregister(TestAdapter.adapter_code)


def create_attempt(order, customer, method, idempotency_key="payment-once"):
    return PaymentInitiationService().initiate(
        order_reference=order.order_reference,
        customer_reference=customer.pk,
        amount=order.total_amount,
        currency=order.currency,
        payment_method_reference=method.pk,
        idempotency_key=idempotency_key,
    )


@pytest.mark.django_db
def test_initiation_is_idempotent_and_safe_action_is_filtered(order, customer, provider_method):
    first = create_attempt(order, customer, provider_method)
    second = create_attempt(order, customer, provider_method)
    assert first.pk == second.pk
    assert first.status == "pending"
    assert "secret" not in first.customer_action
    assert first.customer_action["url"].startswith("https://")
    assert order.payment_references.get().payment_attempt_reference == first.public_reference


@pytest.mark.django_db
def test_webhook_capture_is_verified_deduplicated_and_projected(order, customer, provider_method):
    attempt = create_attempt(order, customer, provider_method)
    payload = {
        "event_id": "evt-capture-001",
        "event_type": "payment.captured",
        "payment_reference": attempt.public_reference,
        "provider_transaction_reference": "provider-captured-1",
        "merchant_reference": "merchant-test",
        "amount": "1250.00",
        "currency": "TZS",
        "occurred_at": timezone.now().isoformat(),
        "metadata": {"token": "redacted"},
    }
    body = json.dumps(payload).encode()
    event, created = WebhookIngestionService().receive(
        provider_code="test-provider",
        account_code="sandbox",
        raw_body=body,
        headers={"X-Test-Signature": "valid"},
    )
    assert created and event.signature_verified
    WebhookProcessingService().process(event.pk)
    outbox = PaymentEventOutbox.objects.get(event_type="payment.captured")
    from apps.payments.tasks.webhook_tasks import dispatch_commerce_payment_event_task

    dispatch_commerce_payment_event_task.run(str(outbox.pk))
    order.refresh_from_db()
    attempt.refresh_from_db()
    assert attempt.status == "captured"
    assert order.status == "paid"
    assert create_attempt(order, customer, provider_method).pk == attempt.pk
    assert "metadata" in event.safe_payload
    assert event.safe_payload["metadata"] == {}
    duplicate, created = WebhookIngestionService().receive(
        provider_code="test-provider",
        account_code="sandbox",
        raw_body=body,
        headers={"X-Test-Signature": "valid"},
    )
    assert not created and duplicate.pk == event.pk


@pytest.mark.django_db
def test_invalid_signature_is_persisted_rejected_and_does_not_change_attempt(
    order, customer, provider_method
):
    attempt = create_attempt(order, customer, provider_method)
    payload = {
        "event_id": "evt-forged",
        "event_type": "payment.captured",
        "payment_reference": attempt.public_reference,
        "merchant_reference": "merchant-test",
        "amount": "1250.00",
        "currency": "TZS",
        "occurred_at": timezone.now().isoformat(),
    }
    with pytest.raises(Exception) as error:
        WebhookIngestionService().receive(
            provider_code="test-provider",
            account_code="sandbox",
            raw_body=json.dumps(payload).encode(),
            headers={"X-Test-Signature": "invalid"},
        )
    assert getattr(error.value, "code", "") == "PAYMENT_CALLBACK_INVALID"
    attempt.refresh_from_db()
    assert attempt.status == "pending"
    assert WebhookEvent.objects.filter(processing_status="rejected").exists()


@pytest.mark.django_db
def test_wrong_capture_amount_is_held_for_reconciliation(order, customer, provider_method):
    attempt = create_attempt(order, customer, provider_method)
    event = WebhookEvent.objects.create(
        provider_account=provider_method.provider_account,
        provider_event_id="evt-mismatch",
        event_type="payment.captured",
        signature_verified=True,
        merchant_verified=True,
        timestamp_verified=True,
        replay_check_status="passed",
        idempotency_key="test-mismatch",
        processing_status="verified",
        safe_payload={
            "event_type": "payment.captured",
            "payment_reference": attempt.public_reference,
            "provider_transaction_reference": "provider-amount-mismatch",
            "merchant_reference": "merchant-test",
            "amount": "9.00",
            "currency": "TZS",
            "occurred_at": timezone.now().isoformat(),
        },
        payload_hash="a" * 64,
        received_at=timezone.now(),
    )
    WebhookProcessingService().process(event.pk)
    attempt.refresh_from_db()
    order.refresh_from_db()
    assert attempt.status == "pending"
    assert attempt.reconciliation_required
    assert order.status == "pending_payment"


@pytest.mark.django_db
def test_refund_waits_for_finance_owned_approval(order, customer, provider_method):
    attempt = create_attempt(order, customer, provider_method)
    attempt.status = "captured"
    attempt.save(update_fields=("status", "updated_at"))
    refund = RefundService().request_refund(
        attempt_reference=attempt.public_reference,
        requested_amount=Decimal("100.00"),
        currency="TZS",
        refund_type="partial",
        reason_code="customer_request",
        requester_reference=customer.pk,
        idempotency_key="refund-once",
    )
    assert refund.status == "pending_approval"
    with pytest.raises(Exception) as error:
        RefundService().approve(
            refund_reference=refund.refund_reference,
            approver_reference=uuid.uuid4(),
            approval_reference="finance-approval-1",
        )
    assert getattr(error.value, "code", "") == "PAYMENT_REFUND_NOT_ALLOWED"


@pytest.mark.django_db
def test_wrong_order_owner_cannot_create_an_attempt(order, provider_method):
    with pytest.raises(Exception) as error:
        PaymentInitiationService().initiate(
            order_reference=order.order_reference,
            customer_reference=uuid.uuid4(),
            amount=order.total_amount,
            currency=order.currency,
            payment_method_reference=provider_method.pk,
            idempotency_key="wrong-owner",
        )
    assert getattr(error.value, "code", "") == "PAYMENT_ORDER_NOT_ELIGIBLE"
    assert not PaymentAttempt.objects.exists()


@pytest.mark.django_db
def test_ambiguous_timeout_prevents_new_attempt(order, customer, provider_method, monkeypatch):
    adapter = provider_adapter_registry.get(provider_method.provider_account.provider)
    calls = []

    def timeout(**kwargs):
        calls.append(kwargs["attempt"].pk)
        raise PaymentProviderTimeout()

    monkeypatch.setattr(adapter, "create_payment", timeout)
    first = create_attempt(order, customer, provider_method, "timeout-key")
    repeated = create_attempt(order, customer, provider_method, "timeout-key")
    assert first.pk == repeated.pk
    assert first.status == "pending"
    assert first.reconciliation_required
    assert len(calls) == 1
    with pytest.raises(Exception) as error:
        create_attempt(order, customer, provider_method, "second-key")
    assert getattr(error.value, "code", "") == "STATE_CONFLICT"


@pytest.mark.django_db
def test_reused_provider_event_id_with_changed_body_is_rejected(
    order, customer, provider_method
):
    attempt = create_attempt(order, customer, provider_method)
    payload = {
        "event_id": "evt-collision",
        "event_type": "payment.pending",
        "payment_reference": attempt.public_reference,
        "provider_transaction_reference": "provider-1",
        "merchant_reference": "merchant-test",
        "amount": "1250.00",
        "currency": "TZS",
        "occurred_at": timezone.now().isoformat(),
    }
    service = WebhookIngestionService()
    service.receive(
        provider_code="test-provider",
        account_code="sandbox",
        raw_body=json.dumps(payload).encode(),
        headers={"X-Test-Signature": "valid"},
    )
    payload["amount"] = "1251.00"
    with pytest.raises(Exception) as error:
        service.receive(
            provider_code="test-provider",
            account_code="sandbox",
            raw_body=json.dumps(payload).encode(),
            headers={"X-Test-Signature": "valid"},
        )
    assert getattr(error.value, "code", "") == "PAYMENT_CALLBACK_REPLAYED"
    assert WebhookEvent.objects.filter(replay_check_status="collision").exists()


@pytest.mark.django_db
def test_stale_provider_timestamp_is_rejected(order, customer, provider_method):
    attempt = create_attempt(order, customer, provider_method)
    payload = {
        "event_id": "evt-stale",
        "event_type": "payment.captured",
        "payment_reference": attempt.public_reference,
        "provider_transaction_reference": "provider-stale",
        "merchant_reference": "merchant-test",
        "amount": "1250.00",
        "currency": "TZS",
        "occurred_at": (timezone.now() - timezone.timedelta(hours=1)).isoformat(),
    }
    with pytest.raises(Exception) as error:
        WebhookIngestionService().receive(
            provider_code="test-provider",
            account_code="sandbox",
            raw_body=json.dumps(payload).encode(),
            headers={"X-Test-Signature": "valid"},
        )
    assert getattr(error.value, "code", "") == "PAYMENT_CALLBACK_INVALID"
    attempt.refresh_from_db()
    assert attempt.status == "pending"


@pytest.mark.django_db
def test_wrong_merchant_callback_is_rejected(order, customer, provider_method):
    attempt = create_attempt(order, customer, provider_method)
    payload = {
        "event_id": "evt-wrong-merchant",
        "event_type": "payment.captured",
        "payment_reference": attempt.public_reference,
        "provider_transaction_reference": "provider-wrong-merchant",
        "merchant_reference": "another-merchant",
        "amount": "1250.00",
        "currency": "TZS",
        "occurred_at": timezone.now().isoformat(),
    }
    with pytest.raises(Exception) as error:
        WebhookIngestionService().receive(
            provider_code="test-provider",
            account_code="sandbox",
            raw_body=json.dumps(payload).encode(),
            headers={"X-Test-Signature": "valid"},
        )
    assert getattr(error.value, "code", "") == "PAYMENT_CALLBACK_INVALID"
    attempt.refresh_from_db()
    assert attempt.status == "pending"


@pytest.mark.django_db
def test_client_cannot_apply_captured_status_directly():
    with pytest.raises(ValueError, match="verified provider evidence"):
        PaymentStatusService().transition(
            attempt_reference="unknown",
            new_status="captured",
            source="client_request",
        )


@pytest.mark.django_db
def test_customer_api_uses_own_order_and_hides_other_customers_attempts(
    order, customer, provider_method
):
    bootstrap_rbac()
    grant_role(customer, "student_customer")
    client = APIClient()
    client.force_authenticate(user=customer)
    methods = client.get("/api/v1/payments/methods/")
    assert methods.status_code == 200
    assert len(methods.data["data"]) == 1
    created = client.post(
        "/api/v1/payments/attempts/",
        {
            "order_reference": order.order_reference,
            "payment_method_reference": str(provider_method.pk),
            "idempotency_key": "api-idempotency",
        },
        format="json",
    )
    assert created.status_code == 201
    reference = created.data["data"]["public_reference"]

    other = User.objects.create_user(
        email=f"outsider-{uuid.uuid4().hex}@example.com",
        password="Test-password-123",
        account_status="active",
        is_verified=True,
    )
    grant_role(other, "student_customer")
    client.force_authenticate(user=other)
    response = client.get(f"/api/v1/payments/attempts/{reference}/")
    assert response.status_code == 404
