from django.db import transaction

from apps.common.exceptions import DomainError
from apps.communication_orchestration.models import (
    CommunicationWorkflow,
    CommunicationWorkflowAuditEvent,
    CommunicationWorkflowVersion,
)
from apps.communication_orchestration.services.event_catalog import (
    SAFE_CONTEXT_KEYS,
    TRUSTED_SOURCE_MODULES,
)
from apps.notifications.models import NotificationEventDefinition, NotificationTemplate


class CommunicationWorkflowService:
    def create(self, *, actor, data, correlation_id=""):
        contract = self._contract(data.get("source_module"), data.get("event_type"))
        if not contract:
            raise DomainError("Event is not registered for orchestration.", code="EVENT_NOT_ALLOWED")
        if data.get("notification_event_code", contract["notification_event_code"]) != contract[
            "notification_event_code"
        ]:
            raise DomainError("Notification event is not approved.", code="TEMPLATE_NOT_ALLOWED")
        category = data.get("communication_category", "transactional")
        if category not in {"transactional", "security", "operational"}:
            raise DomainError(
                "Engagement and marketing workflows require approved policy.",
                code="POLICY_NOT_APPROVED",
            )
        mapping = data.get("safe_context_mapping") or {}
        if (
            not isinstance(mapping, dict)
            or not set(mapping).issubset(SAFE_CONTEXT_KEYS)
            or any(value not in SAFE_CONTEXT_KEYS for value in mapping.values())
        ):
            raise DomainError("Safe context mapping is invalid.", code="WORKFLOW_SCHEMA_INVALID")
        workflow = CommunicationWorkflow.objects.create(
            workflow_key=data["workflow_key"],
            name=data["name"],
            description=data.get("description", ""),
            source_module=data["source_module"],
            event_type=data["event_type"],
            notification_event_code=contract["notification_event_code"],
            recipient_strategy=contract["recipient_strategy"],
            communication_category=category,
            purpose=data["purpose"],
            safe_context_mapping=mapping,
            requires_consent=False,
            created_by=actor,
            updated_by=actor,
        )
        self._audit(
            workflow,
            actor=actor,
            action="workflow.created",
            reason="Created in draft state.",
            previous={},
            current=self.snapshot(workflow),
            correlation_id=correlation_id,
        )
        return workflow

    @transaction.atomic
    def update(self, *, workflow_id, actor, data, reason, correlation_id=""):
        if not reason.strip():
            raise DomainError("A change reason is required.", code="REASON_REQUIRED")
        workflow = CommunicationWorkflow.objects.select_for_update().get(pk=workflow_id)
        if workflow.status == "enabled":
            raise DomainError("Disable a workflow before editing it.", code="WORKFLOW_MUST_BE_DISABLED")
        previous = self.snapshot(workflow)
        for field in ("name", "description", "purpose"):
            if field in data:
                setattr(workflow, field, data[field])
        if "safe_context_mapping" in data:
            mapping = data["safe_context_mapping"]
            if (
                not isinstance(mapping, dict)
                or not set(mapping).issubset(SAFE_CONTEXT_KEYS)
                or any(value not in SAFE_CONTEXT_KEYS for value in mapping.values())
            ):
                raise DomainError("Safe context mapping is invalid.", code="WORKFLOW_SCHEMA_INVALID")
            workflow.safe_context_mapping = mapping
        workflow.updated_by = actor
        workflow.save()
        self._audit(
            workflow,
            actor=actor,
            action="workflow.updated",
            reason=reason,
            previous=previous,
            current=self.snapshot(workflow),
            correlation_id=correlation_id,
        )
        return workflow

    @transaction.atomic
    def set_enabled(self, *, workflow_id, actor, enabled, reason, correlation_id=""):
        if not reason.strip():
            raise DomainError("A change reason is required.", code="REASON_REQUIRED")
        workflow = CommunicationWorkflow.objects.select_for_update().get(pk=workflow_id)
        previous = self.snapshot(workflow)
        if enabled:
            self._validate_module07(workflow)
            workflow.status = "enabled"
            workflow.version += 1
            version = CommunicationWorkflowVersion.objects.create(
                workflow=workflow,
                version_number=workflow.version,
                definition_snapshot=self.snapshot(workflow, status="enabled"),
                published_by=actor,
            )
        else:
            workflow.status = "disabled"
            version = None
        workflow.updated_by = actor
        workflow.save()
        self._audit(
            workflow,
            actor=actor,
            action="workflow.enabled" if enabled else "workflow.disabled",
            reason=reason,
            previous=previous,
            current=self.snapshot(workflow),
            correlation_id=correlation_id,
        )
        return workflow, version

    @staticmethod
    def _contract(source_module, event_type):
        return TRUSTED_SOURCE_MODULES.get(source_module, {}).get(event_type)

    @staticmethod
    def _validate_module07(workflow):
        if workflow.communication_category in {"marketing", "engagement"}:
            raise DomainError("Optional engagement is not approved.", code="POLICY_NOT_APPROVED")
        contract = CommunicationWorkflowService._contract(
            workflow.source_module, workflow.event_type
        )
        if not contract or workflow.notification_event_code != contract["notification_event_code"]:
            raise DomainError("Workflow mapping is not registered.", code="WORKFLOW_SCHEMA_INVALID")
        definition = NotificationEventDefinition.objects.filter(
            event_code=workflow.notification_event_code,
            owning_module=workflow.source_module,
            is_active=True,
        ).first()
        template = NotificationTemplate.objects.filter(
            code=workflow.notification_event_code,
            status="published",
            owning_module=workflow.source_module,
        ).first()
        if not definition or not template:
            raise DomainError("Module 07 template contract is unavailable.", code="MODULE_07_NOT_READY")

    @staticmethod
    def snapshot(workflow, *, status=None):
        return {
            "workflow_key": workflow.workflow_key,
            "name": workflow.name,
            "source_module": workflow.source_module,
            "event_type": workflow.event_type,
            "notification_event_code": workflow.notification_event_code,
            "recipient_strategy": workflow.recipient_strategy,
            "communication_category": workflow.communication_category,
            "purpose": workflow.purpose,
            "safe_context_mapping": workflow.safe_context_mapping,
            "status": status or workflow.status,
            "version": workflow.version,
        }

    @staticmethod
    def _audit(workflow, *, actor, action, reason, previous, current, correlation_id):
        CommunicationWorkflowAuditEvent.objects.create(
            workflow=workflow,
            actor=actor,
            action=action,
            reason=reason[:300],
            previous_definition=previous,
            new_definition=current,
            correlation_id=correlation_id[:100],
        )
