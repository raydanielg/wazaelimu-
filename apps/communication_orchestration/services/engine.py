import hashlib
import json
import uuid

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.communication_orchestration.models import (
    CommunicationIntent,
    CommunicationWorkflow,
    WorkflowEventInbox,
    WorkflowExecution,
)
from apps.communication_orchestration.services.eligibility import (
    CommunicationEligibilityService,
)
from apps.communication_orchestration.services.event_catalog import (
    TRUSTED_SOURCE_MODULES,
)
from apps.communication_orchestration.services.recipient_resolver import (
    CommunicationRecipientResolver,
)
from apps.payments.models import PaymentEventOutbox


def _digest(payload):
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


class CommunicationEventIngestionService:
    """Consumes only persisted, trusted owner-module events; never accepts client payloads."""

    def __init__(self, *, resolver=None, eligibility=None):
        self.resolver = resolver or CommunicationRecipientResolver()
        self.eligibility = eligibility or CommunicationEligibilityService()

    def ingest_payment_event(self, *, source_event_id, event_type, correlation_id=""):
        if event_type not in TRUSTED_SOURCE_MODULES["payments"]:
            raise DomainError("Payment event is not registered.", code="EVENT_NOT_ALLOWED")
        event = PaymentEventOutbox.objects.filter(
            event_id=source_event_id, event_type=event_type
        ).first()
        if not event:
            raise DomainError(
                "Trusted payment event was not found.", code="SOURCE_EVENT_NOT_FOUND", status_code=404
            )
        digest_payload = {
            "event_type": event.event_type,
            "aggregate_reference": event.aggregate_reference,
            "payload": event.payload,
        }
        digest = _digest(digest_payload)
        safe_payload = {
            "payment_attempt_reference": str(
                event.payload.get("payment_attempt_reference") or event.aggregate_reference
            )[:120],
            "aggregate_reference": event.aggregate_reference[:120],
            "order_reference": str(event.payload.get("order_reference") or "")[:80],
        }
        conflict = False
        with transaction.atomic():
            inbox, created = WorkflowEventInbox.objects.get_or_create(
                source_module="payments",
                source_event_id=event.event_id,
                defaults={
                    "event_type": event.event_type,
                    "payload_digest": digest,
                    "safe_payload": safe_payload,
                    "correlation_id": (correlation_id or event.correlation_id)[:100],
                },
            )
            if not created:
                if inbox.event_type != event.event_type or inbox.payload_digest != digest:
                    inbox.status = "conflict"
                    inbox.failure_code = "DUPLICATE_EVENT_PAYLOAD_CONFLICT"
                    inbox.save(
                        update_fields=("status", "failure_code", "updated_at")
                    )
                    conflict = True
                else:
                    return inbox, False
            else:
                self._process(inbox)
        if conflict:
            raise DomainError(
                "Conflicting duplicate source event.",
                code="DUPLICATE_EVENT_CONFLICT",
                status_code=409,
            )
        return inbox, True

    def _process(self, inbox):
        contract = TRUSTED_SOURCE_MODULES.get(inbox.source_module, {}).get(inbox.event_type)
        if not contract:
            inbox.status = "failed"
            inbox.failure_code = "EVENT_NOT_ALLOWED"
            inbox.processed_at = timezone.now()
            inbox.save(update_fields=("status", "failure_code", "processed_at", "updated_at"))
            return
        inbox.status = "processing"
        inbox.save(update_fields=("status", "updated_at"))
        workflows = CommunicationWorkflow.objects.filter(
            status="enabled",
            source_module=inbox.source_module,
            event_type=inbox.event_type,
        ).order_by("workflow_key")
        unresolved = False
        for workflow in workflows:
            resolved = self.resolver.resolve(
                source_module=inbox.source_module,
                event_type=inbox.event_type,
                payload=inbox.safe_payload,
            )
            if not resolved:
                unresolved = True
                continue
            recipient = resolved["recipient"]
            try:
                with transaction.atomic():
                    execution, created = WorkflowExecution.objects.get_or_create(
                        workflow=workflow,
                        source_event=inbox,
                        recipient=recipient,
                        defaults={
                            "workflow_version": workflow.versions.order_by("-version_number").first(),
                            "correlation_id": inbox.correlation_id,
                        },
                    )
                    if not created:
                        continue
                    decision = self.eligibility.evaluate(
                        workflow=workflow, recipient=recipient
                    )
                    execution.eligibility_status = decision["status"]
                    execution.reason_code = decision["reason"]
                    if decision["status"] != "eligible":
                        execution.status = decision["status"]
                        execution.completed_at = timezone.now()
                        execution.save(
                            update_fields=(
                                "eligibility_status",
                                "reason_code",
                                "status",
                                "completed_at",
                                "updated_at",
                            )
                        )
                        continue
                    context = self._safe_context(workflow, resolved["safe_context"])
                    intent_idempotency = str(
                        uuid.uuid5(
                            uuid.NAMESPACE_URL,
                            f"communication:{workflow.pk}:{inbox.source_event_id}:{recipient.pk}",
                        )
                    )
                    CommunicationIntent.objects.create(
                        execution=execution,
                        recipient=recipient,
                        template_key=contract["notification_event_code"],
                        communication_category=workflow.communication_category,
                        purpose=workflow.purpose,
                        safe_context_payload=context,
                        idempotency_key=intent_idempotency,
                    )
                    execution.status = "intent_created"
                    execution.completed_at = timezone.now()
                    execution.save(
                        update_fields=("status", "completed_at", "updated_at")
                    )
            except IntegrityError:
                execution = WorkflowExecution.objects.filter(
                    workflow=workflow,
                    source_event=inbox,
                    recipient=recipient,
                ).first()
                if not execution:
                    raise
        inbox.status = "failed" if unresolved else "processed"
        inbox.failure_code = "RECIPIENT_UNAVAILABLE" if unresolved else ""
        inbox.processed_at = timezone.now()
        inbox.save(
            update_fields=("status", "failure_code", "processed_at", "updated_at")
        )

    @staticmethod
    def _safe_context(workflow, context):
        mapping = workflow.safe_context_mapping
        if not mapping:
            return {key: value for key, value in context.items() if key in {"order_reference", "currency", "amount_display"}}
        result = {}
        for output_key, source_key in mapping.items():
            if output_key in {"order_reference", "currency", "amount_display"} and source_key in context:
                result[output_key] = context[source_key]
        return result
