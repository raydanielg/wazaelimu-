import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class Base(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class CommunicationWorkflow(Base):
    STATUSES = (
        ("draft", "Draft"),
        ("enabled", "Enabled"),
        ("disabled", "Disabled"),
        ("archived", "Archived"),
    )
    CATEGORIES = (
        ("transactional", "Transactional"),
        ("security", "Security"),
        ("operational", "Operational"),
        ("engagement", "Engagement"),
        ("marketing", "Marketing"),
    )
    RECIPIENT_STRATEGIES = (
        ("payment_order_customer", "Payment order customer"),
        ("refund_order_customer", "Refund order customer"),
    )

    workflow_key = models.SlugField(max_length=100, unique=True)
    name = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    source_module = models.CharField(max_length=60)
    event_type = models.CharField(max_length=100)
    notification_event_code = models.CharField(max_length=120)
    recipient_strategy = models.CharField(max_length=60, choices=RECIPIENT_STRATEGIES)
    communication_category = models.CharField(max_length=24, choices=CATEGORIES)
    purpose = models.CharField(max_length=160)
    safe_context_mapping = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=STATUSES, default="draft", db_index=True)
    version = models.PositiveIntegerField(default=0)
    requires_consent = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        indexes = (models.Index(fields=("status", "source_module", "event_type")),)


class CommunicationWorkflowVersion(Base):
    workflow = models.ForeignKey(
        CommunicationWorkflow, on_delete=models.PROTECT, related_name="versions"
    )
    version_number = models.PositiveIntegerField()
    definition_snapshot = models.JSONField(default=dict)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    published_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("workflow", "version_number"),
                name="comm_workflow_version_unique",
            ),
        )


class WorkflowEventInbox(Base):
    STATES = (
        ("received", "Received"),
        ("processing", "Processing"),
        ("processed", "Processed"),
        ("conflict", "Conflict"),
        ("failed", "Failed"),
    )
    source_module = models.CharField(max_length=60)
    source_event_id = models.UUIDField()
    event_type = models.CharField(max_length=100)
    payload_digest = models.CharField(max_length=64)
    safe_payload = models.JSONField(default=dict)
    status = models.CharField(max_length=16, choices=STATES, default="received", db_index=True)
    failure_code = models.CharField(max_length=80, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    received_at = models.DateTimeField(default=timezone.now, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("source_module", "source_event_id"),
                name="comm_inbox_source_event_unique",
            ),
        )
        indexes = (models.Index(fields=("status", "received_at")),)


class WorkflowExecution(Base):
    STATUSES = (
        ("matched", "Matched"),
        ("suppressed", "Suppressed"),
        ("blocked", "Blocked"),
        ("intent_created", "Intent created"),
        ("failed", "Failed"),
    )
    workflow = models.ForeignKey(
        CommunicationWorkflow, on_delete=models.PROTECT, related_name="executions"
    )
    workflow_version = models.ForeignKey(
        CommunicationWorkflowVersion, null=True, blank=True, on_delete=models.PROTECT
    )
    source_event = models.ForeignKey(
        WorkflowEventInbox, on_delete=models.PROTECT, related_name="executions"
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    status = models.CharField(max_length=20, choices=STATUSES, default="matched", db_index=True)
    eligibility_status = models.CharField(max_length=20, default="eligible")
    reason_code = models.CharField(max_length=80, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("workflow", "source_event", "recipient"),
                name="comm_execution_workflow_event_recipient_unique",
            ),
        )
        indexes = (models.Index(fields=("status", "-created_at")),)


class CommunicationIntent(Base):
    INTEGRATION_STATES = (
        ("pending", "Pending"),
        ("blocked", "Blocked"),
        ("accepted", "Accepted by Module 07"),
        ("suppressed", "Suppressed by Module 07"),
        ("retryable_failure", "Retryable failure"),
        ("permanent_failure", "Permanent failure"),
    )
    execution = models.OneToOneField(
        WorkflowExecution, on_delete=models.PROTECT, related_name="intent"
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    template_key = models.CharField(max_length=120)
    communication_category = models.CharField(max_length=24)
    purpose = models.CharField(max_length=160)
    safe_context_payload = models.JSONField(default=dict)
    idempotency_key = models.CharField(max_length=180, unique=True)
    integration_status = models.CharField(
        max_length=24, choices=INTEGRATION_STATES, default="pending", db_index=True
    )
    integration_reason = models.CharField(max_length=80, blank=True)
    notification_reference = models.CharField(max_length=80, blank=True, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now, db_index=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    last_reconciled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("integration_status", "next_attempt_at")),)


class CommunicationWorkflowAuditEvent(Base):
    workflow = models.ForeignKey(
        CommunicationWorkflow, on_delete=models.PROTECT, related_name="audit_events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    action = models.CharField(max_length=80, db_index=True)
    reason = models.CharField(max_length=300)
    previous_definition = models.JSONField(default=dict, blank=True)
    new_definition = models.JSONField(default=dict, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
