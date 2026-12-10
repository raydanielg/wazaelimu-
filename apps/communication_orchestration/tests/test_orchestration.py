import uuid

import pytest
from django.test import override_settings
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.communication_orchestration.models import (
    CommunicationIntent,
    CommunicationWorkflow,
    WorkflowEventInbox,
    WorkflowExecution,
)
from apps.communication_orchestration.services.engine import (
    CommunicationEventIngestionService,
)
from apps.communication_orchestration.services.intents import CommunicationIntentService
from apps.communication_orchestration.services.module07_adapter import (
    Module07HandoffAdapter,
)
from apps.identity.tests.conftest import create_verified_user
from apps.payments.models import PaymentEventOutbox


@pytest.fixture
def customer(db):
    return create_verified_user(email=f"communication-{uuid.uuid4().hex}@example.com")


class FakeResolver:
    def __init__(self, user):
        self.user = user

    def resolve(self, **kwargs):
        return {
            "recipient": self.user,
            "safe_context": {
                "order_reference": "ORD-TRUSTED",
                "currency": "TZS",
                "amount_display": "1000.00 TZS",
            },
        }


class Eligible:
    def evaluate(self, **kwargs):
        return {"status": "eligible", "reason": ""}


class BlockedAdapter:
    def submit(self, intent):
        return {"status": "blocked", "reason": "MODULE_07_NOT_READY"}


@pytest.fixture
def trusted_payment_event(db, customer):
    event_id = uuid.uuid4()
    event = PaymentEventOutbox.objects.create(
        event_id=event_id,
        event_type="payment.captured",
        idempotency_key=f"payment-event-{event_id}",
        aggregate_reference="PAY-TRUSTED",
        payload={
            "event_id": str(event_id),
            "event_type": "payment.captured",
            "payment_attempt_reference": "PAY-TRUSTED",
            "order_reference": "ORD-TRUSTED",
            "customer_reference": str(customer.pk),
        },
        available_at=timezone.now(),
    )
    workflow = CommunicationWorkflow.objects.create(
        workflow_key="payment-captured-test",
        name="Payment confirmation test",
        source_module="payments",
        event_type="payment.captured",
        notification_event_code="payment.success",
        recipient_strategy="payment_order_customer",
        communication_category="transactional",
        purpose="Paid order confirmation",
        status="enabled",
        version=1,
    )
    return event, workflow


def test_payment_outbox_event_creates_one_minimized_intent(
    customer, trusted_payment_event
):
    event, workflow = trusted_payment_event
    service = CommunicationEventIngestionService(
        resolver=FakeResolver(customer), eligibility=Eligible()
    )
    inbox, created = service.ingest_payment_event(
        source_event_id=event.event_id,
        event_type=event.event_type,
        correlation_id="correlation-test",
    )
    replay, replay_created = service.ingest_payment_event(
        source_event_id=event.event_id,
        event_type=event.event_type,
    )

    assert created and not replay_created
    assert replay.pk == inbox.pk
    assert inbox.status == "processed"
    assert WorkflowExecution.objects.filter(
        workflow=workflow, source_event=inbox, recipient=customer
    ).count() == 1
    intent = CommunicationIntent.objects.get(execution__source_event=inbox)
    assert intent.integration_status == "pending"
    assert intent.safe_context_payload == {
        "order_reference": "ORD-TRUSTED",
        "currency": "TZS",
        "amount_display": "1000.00 TZS",
    }
    assert "customer_reference" not in intent.safe_context_payload


def test_changed_payload_on_duplicate_source_id_is_quarantined(
    customer, trusted_payment_event
):
    event, _ = trusted_payment_event
    service = CommunicationEventIngestionService(
        resolver=FakeResolver(customer), eligibility=Eligible()
    )
    service.ingest_payment_event(source_event_id=event.event_id, event_type=event.event_type)
    event.payload = {**event.payload, "order_reference": "ORD-TAMPERED"}
    event.save(update_fields=("payload", "updated_at"))
    with pytest.raises(DomainError) as exc:
        service.ingest_payment_event(
            source_event_id=event.event_id, event_type=event.event_type
        )
    assert exc.value.code == "DUPLICATE_EVENT_CONFLICT"
    assert WorkflowEventInbox.objects.get().status == "conflict"


def test_module07_not_ready_keeps_intent_blocked(customer, trusted_payment_event):
    event, _ = trusted_payment_event
    inbox, _ = CommunicationEventIngestionService(
        resolver=FakeResolver(customer), eligibility=Eligible()
    ).ingest_payment_event(source_event_id=event.event_id, event_type=event.event_type)
    intent = CommunicationIntent.objects.get(execution__source_event=inbox)
    result = CommunicationIntentService(adapter=BlockedAdapter()).handoff(intent.pk)
    assert result.integration_status == "blocked"
    assert result.integration_reason == "MODULE_07_NOT_READY"
    assert not result.notification_reference


@override_settings(COMMUNICATION_ORCHESTRATION_MODULE07_HANDOFF_ENABLED=False)
def test_default_module07_adapter_is_fail_closed(customer, trusted_payment_event):
    event, _ = trusted_payment_event
    inbox, _ = CommunicationEventIngestionService(
        resolver=FakeResolver(customer), eligibility=Eligible()
    ).ingest_payment_event(source_event_id=event.event_id, event_type=event.event_type)
    intent = CommunicationIntent.objects.get(execution__source_event=inbox)
    result = Module07HandoffAdapter().submit(intent)
    assert result == {"status": "blocked", "reason": "MODULE_07_NOT_READY"}
