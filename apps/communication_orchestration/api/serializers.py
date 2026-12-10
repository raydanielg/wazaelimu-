from rest_framework import serializers

from apps.communication_orchestration.models import (
    CommunicationIntent,
    CommunicationWorkflow,
    WorkflowEventInbox,
    WorkflowExecution,
)
from apps.communication_orchestration.services.event_catalog import TRUSTED_SOURCE_MODULES


class InternalEventSerializer(serializers.Serializer):
    source_module = serializers.CharField(max_length=60)
    source_event_id = serializers.UUIDField()
    event_type = serializers.CharField(max_length=100)

    def validate(self, attrs):
        if set(self.initial_data) != {"source_module", "source_event_id", "event_type"}:
            raise serializers.ValidationError("Only trusted event references are accepted.")
        source, event_type = attrs["source_module"], attrs["event_type"]
        if event_type not in TRUSTED_SOURCE_MODULES.get(source, {}):
            raise serializers.ValidationError({"event_type": "Event is not registered."})
        if source != "payments":
            raise serializers.ValidationError({"source_module": "Source is not integrated yet."})
        return attrs


class WorkflowCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = CommunicationWorkflow
        fields = (
            "workflow_key",
            "name",
            "description",
            "source_module",
            "event_type",
            "notification_event_code",
            "communication_category",
            "purpose",
            "safe_context_mapping",
            "requires_consent",
        )

    def validate(self, attrs):
        event = TRUSTED_SOURCE_MODULES.get(attrs.get("source_module"), {}).get(
            attrs.get("event_type")
        )
        if not event:
            raise serializers.ValidationError({"event_type": "Event is not registered."})
        if attrs.get("notification_event_code") not in {
            None,
            "",
            event["notification_event_code"],
        }:
            raise serializers.ValidationError(
                {"notification_event_code": "Template mapping is not approved."}
            )
        category = attrs.get("communication_category", "transactional")
        if category not in {"transactional", "security", "operational"}:
            raise serializers.ValidationError(
                {"communication_category": "Optional engagement policy is not approved."}
            )
        if attrs.get("requires_consent"):
            raise serializers.ValidationError(
                {"requires_consent": "No consent policy is integrated for this workflow."}
            )
        return attrs


class WorkflowUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=180, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    purpose = serializers.CharField(max_length=160, required=False)
    safe_context_mapping = serializers.DictField(required=False)
    reason = serializers.CharField(max_length=300)


class WorkflowActionSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300)


class WorkflowSerializer(serializers.ModelSerializer):
    class Meta:
        model = CommunicationWorkflow
        fields = (
            "id",
            "workflow_key",
            "name",
            "description",
            "source_module",
            "event_type",
            "notification_event_code",
            "recipient_strategy",
            "communication_category",
            "purpose",
            "safe_context_mapping",
            "status",
            "version",
            "requires_consent",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class ExecutionSerializer(serializers.ModelSerializer):
    source_event_id = serializers.UUIDField(source="source_event.source_event_id", read_only=True)
    workflow_key = serializers.CharField(source="workflow.workflow_key", read_only=True)
    recipient_reference = serializers.UUIDField(source="recipient_id", read_only=True)

    class Meta:
        model = WorkflowExecution
        fields = (
            "id",
            "workflow_key",
            "source_event_id",
            "recipient_reference",
            "status",
            "eligibility_status",
            "reason_code",
            "correlation_id",
            "started_at",
            "completed_at",
        )


class IntentSerializer(serializers.ModelSerializer):
    workflow_key = serializers.CharField(source="execution.workflow.workflow_key", read_only=True)
    recipient_reference = serializers.UUIDField(source="recipient_id", read_only=True)

    class Meta:
        model = CommunicationIntent
        fields = (
            "id",
            "workflow_key",
            "recipient_reference",
            "template_key",
            "communication_category",
            "purpose",
            "safe_context_payload",
            "integration_status",
            "integration_reason",
            "notification_reference",
            "attempts",
            "next_attempt_at",
            "accepted_at",
        )


class InboxExceptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkflowEventInbox
        fields = (
            "id",
            "source_module",
            "source_event_id",
            "event_type",
            "status",
            "failure_code",
            "correlation_id",
            "received_at",
            "processed_at",
        )
