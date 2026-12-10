import uuid

from django.core.exceptions import ValidationError
from django.db import models

PAYMENT_STATUSES = (
    ("created", "Created"),
    ("initiating", "Initiating"),
    ("pending", "Pending"),
    ("requires_customer_action", "Requires customer action"),
    ("authorized", "Authorized"),
    ("processing", "Processing"),
    ("captured", "Captured"),
    ("failed", "Failed"),
    ("expired", "Expired"),
    ("cancelled", "Cancelled"),
    ("reversed", "Reversed"),
    ("disputed", "Disputed"),
)
TERMINAL_PAYMENT_STATUSES = {"captured", "failed", "expired", "cancelled", "reversed"}
ACTIVE_PAYMENT_STATUSES = {
    "created",
    "initiating",
    "pending",
    "requires_customer_action",
    "authorized",
    "processing",
}


class PaymentModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AppendOnlyPaymentModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.pk and type(self)._default_manager.filter(pk=self.pk).exists():
            raise ValueError("Payment history records are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Payment history records cannot be deleted.")


class PaymentProvider(PaymentModel):
    code = models.SlugField(max_length=60, unique=True)
    display_name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    adapter_code = models.SlugField(max_length=60)
    environment = models.CharField(
        max_length=16, choices=(("sandbox", "Sandbox"), ("production", "Production"))
    )
    status = models.CharField(
        max_length=16,
        choices=(
            ("disabled", "Disabled"),
            ("enabled", "Enabled"),
            ("degraded", "Degraded"),
        ),
        default="disabled",
        db_index=True,
    )
    supported_currencies = models.JSONField(default=list, blank=True)
    declared_capabilities = models.JSONField(default=dict, blank=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("status", "environment")),)


class ProviderAccount(PaymentModel):
    provider = models.ForeignKey(
        PaymentProvider, on_delete=models.PROTECT, related_name="accounts"
    )
    account_code = models.SlugField(max_length=60)
    account_label = models.CharField(max_length=120)
    merchant_reference = models.CharField(max_length=160)
    environment = models.CharField(
        max_length=16, choices=(("sandbox", "Sandbox"), ("production", "Production"))
    )
    configuration_reference = models.CharField(max_length=180, blank=True)
    secret_reference = models.CharField(max_length=180, blank=True)
    status = models.CharField(
        max_length=16,
        choices=(("inactive", "Inactive"), ("active", "Active"), ("suspended", "Suspended")),
        default="inactive",
        db_index=True,
    )
    last_verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("provider", "account_code", "environment"),
                name="payments_provider_account_unique",
            ),
        )

    def clean(self):
        if self.environment != self.provider.environment:
            raise ValidationError({"environment": "Provider and account environments must match."})


class PaymentMethodDefinition(PaymentModel):
    provider_account = models.ForeignKey(
        ProviderAccount, on_delete=models.PROTECT, related_name="payment_methods"
    )
    method_code = models.SlugField(max_length=60)
    display_name = models.CharField(max_length=120)
    status = models.CharField(
        max_length=16,
        choices=(("inactive", "Inactive"), ("active", "Active")),
        default="inactive",
        db_index=True,
    )
    currency_codes = models.JSONField(default=list)
    country_codes = models.JSONField(default=list, blank=True)
    minimum_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    maximum_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    customer_action_type = models.CharField(
        max_length=32,
        choices=(
            ("none", "None"),
            ("redirect", "Redirect"),
            ("ussd", "USSD"),
            ("provider_specific", "Provider specific"),
        ),
        default="provider_specific",
    )
    declared_capabilities = models.JSONField(default=dict, blank=True)
    display_order = models.PositiveSmallIntegerField(default=100)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("provider_account", "method_code"),
                name="payments_method_account_code_unique",
            ),
        )
        ordering = ("display_order", "display_name")

    def clean(self):
        if (
            self.minimum_amount is not None
            and self.maximum_amount is not None
            and self.minimum_amount > self.maximum_amount
        ):
            raise ValidationError({"maximum_amount": "Must be at least the minimum amount."})


class PaymentAttempt(PaymentModel):
    public_reference = models.CharField(max_length=36, unique=True, db_index=True)
    order_reference = models.CharField(max_length=40, db_index=True)
    customer_reference = models.UUIDField(db_index=True)
    provider_account = models.ForeignKey(
        ProviderAccount, on_delete=models.PROTECT, related_name="payment_attempts"
    )
    payment_method = models.ForeignKey(
        PaymentMethodDefinition, on_delete=models.PROTECT, related_name="payment_attempts"
    )
    attempt_sequence = models.PositiveSmallIntegerField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(
        max_length=32, choices=PAYMENT_STATUSES, default="created", db_index=True
    )
    idempotency_key = models.CharField(max_length=128)
    provider_transaction_reference = models.CharField(max_length=180, blank=True)
    customer_action = models.JSONField(default=dict, blank=True)
    initiated_at = models.DateTimeField(null=True, blank=True)
    authorized_at = models.DateTimeField(null=True, blank=True)
    captured_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    expired_at = models.DateTimeField(null=True, blank=True)
    provider_expiry_at = models.DateTimeField(null=True, blank=True)
    last_status_inquiry_at = models.DateTimeField(null=True, blank=True)
    failure_code = models.CharField(max_length=80, blank=True)
    safe_failure_message = models.CharField(max_length=240, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    reconciliation_required = models.BooleanField(default=False, db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("provider_account", "idempotency_key"),
                name="payments_attempt_idempotency_unique",
            ),
            models.UniqueConstraint(
                fields=("order_reference", "attempt_sequence"),
                name="payments_attempt_order_sequence_unique",
            ),
            models.UniqueConstraint(
                fields=("provider_account", "provider_transaction_reference"),
                condition=~models.Q(provider_transaction_reference=""),
                name="payments_attempt_provider_transaction_unique",
            ),
        )
        indexes = (
            models.Index(fields=("order_reference", "status")),
            models.Index(fields=("customer_reference", "created_at")),
            models.Index(fields=("status", "reconciliation_required")),
        )

    def clean(self):
        if self.amount <= 0:
            raise ValidationError({"amount": "Payment amount must be positive."})
        if self.currency != self.currency.upper() or len(self.currency) != 3:
            raise ValidationError({"currency": "Currency must be a 3-character uppercase code."})


class ProviderTransaction(PaymentModel):
    payment_attempt = models.ForeignKey(
        PaymentAttempt, on_delete=models.PROTECT, related_name="provider_transactions"
    )
    provider_account = models.ForeignKey(
        ProviderAccount, on_delete=models.PROTECT, related_name="transactions"
    )
    provider_transaction_reference = models.CharField(max_length=180)
    provider_order_reference = models.CharField(max_length=180, blank=True)
    merchant_reference = models.CharField(max_length=160)
    provider_status = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3)
    transaction_type = models.CharField(max_length=32, default="payment")
    provider_created_at = models.DateTimeField(null=True, blank=True)
    provider_updated_at = models.DateTimeField(null=True, blank=True)
    last_verified_at = models.DateTimeField(null=True, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("provider_account", "provider_transaction_reference"),
                name="payments_transaction_provider_reference_unique",
            ),
        )
        indexes = (models.Index(fields=("payment_attempt", "transaction_type")),)


class WebhookEvent(PaymentModel):
    provider_account = models.ForeignKey(
        ProviderAccount, on_delete=models.PROTECT, related_name="webhook_events"
    )
    provider_event_id = models.CharField(max_length=180, blank=True)
    event_type = models.CharField(max_length=100)
    provider_event_timestamp = models.DateTimeField(null=True, blank=True)
    signature_verified = models.BooleanField(default=False)
    merchant_verified = models.BooleanField(default=False)
    timestamp_verified = models.BooleanField(default=False)
    replay_check_status = models.CharField(max_length=24, default="unchecked")
    idempotency_key = models.CharField(max_length=180)
    processing_status = models.CharField(
        max_length=24,
        choices=(
            ("received", "Received"),
            ("verified", "Verified"),
            ("queued", "Queued"),
            ("processing", "Processing"),
            ("processed", "Processed"),
            ("duplicate", "Duplicate"),
            ("rejected", "Rejected"),
            ("failed", "Failed"),
            ("dead_letter", "Dead letter"),
        ),
        default="received",
        db_index=True,
    )
    safe_payload = models.JSONField(default=dict)
    payload_hash = models.CharField(max_length=64)
    correlation_id = models.CharField(max_length=100, blank=True)
    received_at = models.DateTimeField(db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    failure_code = models.CharField(max_length=80, blank=True)
    retry_count = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("provider_account", "provider_event_id"),
                condition=~models.Q(provider_event_id=""),
                name="payments_webhook_provider_event_unique",
            ),
            models.UniqueConstraint(
                fields=("provider_account", "idempotency_key"),
                name="payments_webhook_idempotency_unique",
            ),
        )
        indexes = (models.Index(fields=("processing_status", "received_at")),)


class PaymentStatusHistory(AppendOnlyPaymentModel):
    payment_attempt = models.ForeignKey(
        PaymentAttempt, on_delete=models.PROTECT, related_name="status_history"
    )
    previous_status = models.CharField(max_length=32, blank=True)
    new_status = models.CharField(max_length=32, choices=PAYMENT_STATUSES)
    source = models.CharField(max_length=32)
    source_event_reference = models.CharField(max_length=180, blank=True)
    reason_code = models.CharField(max_length=100, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)
    occurred_at = models.DateTimeField(db_index=True)
    correlation_id = models.CharField(max_length=100, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("payment_attempt", "source_event_reference"),
                condition=~models.Q(source_event_reference=""),
                name="payments_history_source_event_unique",
            ),
        )
        indexes = (models.Index(fields=("payment_attempt", "occurred_at")),)


class Refund(PaymentModel):
    refund_reference = models.CharField(max_length=36, unique=True, db_index=True)
    payment_attempt = models.ForeignKey(
        PaymentAttempt, on_delete=models.PROTECT, related_name="refunds"
    )
    order_reference = models.CharField(max_length=40, db_index=True)
    requested_amount = models.DecimalField(max_digits=14, decimal_places=2)
    approved_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    completed_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=3)
    refund_type = models.CharField(
        max_length=16, choices=(("full", "Full"), ("partial", "Partial"))
    )
    status = models.CharField(
        max_length=24,
        choices=(
            ("requested", "Requested"),
            ("pending_approval", "Pending approval"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
            ("submitting", "Submitting"),
            ("processing", "Processing"),
            ("completed", "Completed"),
            ("failed", "Failed"),
            ("cancelled", "Cancelled"),
        ),
        default="pending_approval",
        db_index=True,
    )
    reason_code = models.CharField(max_length=80)
    idempotency_key = models.CharField(max_length=128)
    requester_reference = models.UUIDField()
    approver_reference = models.UUIDField(null=True, blank=True)
    approval_reference = models.CharField(max_length=160, blank=True)
    provider_refund_reference = models.CharField(max_length=180, blank=True)
    requested_at = models.DateTimeField()
    approved_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(requested_amount__gt=0),
                name="payments_refund_request_amount_positive",
            ),
            models.UniqueConstraint(
                fields=("provider_refund_reference",),
                condition=~models.Q(provider_refund_reference=""),
                name="payments_refund_provider_reference_unique",
            ),
            models.UniqueConstraint(
                fields=("payment_attempt", "idempotency_key"),
                name="payments_refund_idempotency_unique",
            ),
        )
        indexes = (models.Index(fields=("payment_attempt", "status")),)


class RefundAttempt(PaymentModel):
    refund = models.ForeignKey(Refund, on_delete=models.PROTECT, related_name="attempts")
    attempt_sequence = models.PositiveSmallIntegerField()
    provider_refund_reference = models.CharField(max_length=180, blank=True)
    idempotency_key = models.CharField(max_length=128, unique=True)
    request_timestamp = models.DateTimeField()
    response_timestamp = models.DateTimeField(null=True, blank=True)
    provider_status = models.CharField(max_length=100, blank=True)
    attempt_status = models.CharField(max_length=24, default="created", db_index=True)
    failure_code = models.CharField(max_length=80, blank=True)
    safe_failure_message = models.CharField(max_length=240, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("refund", "attempt_sequence"),
                name="payments_refund_attempt_sequence_unique",
            ),
        )


class RefundStatusHistory(AppendOnlyPaymentModel):
    refund = models.ForeignKey(Refund, on_delete=models.PROTECT, related_name="status_history")
    previous_status = models.CharField(max_length=24, blank=True)
    new_status = models.CharField(max_length=24)
    source = models.CharField(max_length=32)
    source_event_reference = models.CharField(max_length=180, blank=True)
    reason_code = models.CharField(max_length=100, blank=True)
    occurred_at = models.DateTimeField(db_index=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("refund", "source_event_reference"),
                condition=~models.Q(source_event_reference=""),
                name="payments_refund_history_source_event_unique",
            ),
        )


class PaymentDispute(PaymentModel):
    dispute_reference = models.CharField(max_length=36, unique=True)
    payment_attempt = models.ForeignKey(
        PaymentAttempt, on_delete=models.PROTECT, related_name="disputes"
    )
    provider_dispute_reference = models.CharField(max_length=180)
    dispute_type = models.CharField(max_length=60)
    dispute_status = models.CharField(max_length=32, db_index=True)
    disputed_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3)
    reason_code = models.CharField(max_length=100, blank=True)
    evidence_deadline = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField()
    response_submitted_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    outcome = models.CharField(max_length=80, blank=True)
    finance_reference = models.CharField(max_length=160, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("payment_attempt", "provider_dispute_reference"),
                name="payments_dispute_provider_reference_unique",
            ),
        )


class ProviderReconciliationRun(PaymentModel):
    provider_account = models.ForeignKey(
        ProviderAccount, on_delete=models.PROTECT, related_name="reconciliation_runs"
    )
    reconciliation_type = models.CharField(max_length=40, default="transactions")
    period_start = models.DateTimeField()
    period_end = models.DateTimeField()
    run_status = models.CharField(max_length=24, default="started", db_index=True)
    source_reference = models.CharField(max_length=180, blank=True)
    total_records = models.PositiveIntegerField(default=0)
    matched_records = models.PositiveIntegerField(default=0)
    unmatched_records = models.PositiveIntegerField(default=0)
    mismatched_records = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField()
    completed_at = models.DateTimeField(null=True, blank=True)
    failure_code = models.CharField(max_length=80, blank=True)
    created_by_reference = models.CharField(max_length=120, blank=True)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(period_end__gt=models.F("period_start")),
                name="payments_recon_period_ordered",
            ),
        )


class ProviderSettlementReference(PaymentModel):
    provider_account = models.ForeignKey(
        ProviderAccount, on_delete=models.PROTECT, related_name="settlement_reports"
    )
    provider_report_reference = models.CharField(max_length=180)
    period_start = models.DateTimeField()
    period_end = models.DateTimeField()
    report_status = models.CharField(max_length=24, default="retrieved", db_index=True)
    content_hash = models.CharField(max_length=64, blank=True)
    record_count = models.PositiveIntegerField(default=0)
    source_reference = models.CharField(max_length=180, blank=True)
    retrieved_at = models.DateTimeField()
    safe_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("provider_account", "provider_report_reference"),
                name="payments_settlement_provider_reference_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(period_end__gt=models.F("period_start")),
                name="payments_settlement_period_ordered",
            ),
        )


class PaymentReconciliationException(PaymentModel):
    reconciliation_run = models.ForeignKey(
        ProviderReconciliationRun,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="exceptions",
    )
    payment_attempt = models.ForeignKey(
        PaymentAttempt,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reconciliation_exceptions",
    )
    provider_transaction_reference = models.CharField(max_length=180, blank=True)
    exception_type = models.CharField(max_length=60, db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True)
    status = models.CharField(
        max_length=20,
        choices=(("open", "Open"), ("assigned", "Assigned"), ("resolved", "Resolved")),
        default="open",
        db_index=True,
    )
    assigned_to_reference = models.CharField(max_length=120, blank=True)
    resolved_by_reference = models.CharField(max_length=120, blank=True)
    resolution_notes = models.TextField(blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)


class PayoutExecutionReference(PaymentModel):
    finance_payout_reference = models.CharField(max_length=160, unique=True)
    provider_account = models.ForeignKey(
        ProviderAccount, on_delete=models.PROTECT, related_name="payout_executions"
    )
    provider_payout_reference = models.CharField(max_length=180, blank=True)
    execution_status = models.CharField(max_length=24, default="submitted", db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3)
    approval_reference = models.CharField(max_length=160)
    submitted_at = models.DateTimeField()
    last_status_inquiry_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)


class PaymentEventOutbox(PaymentModel):
    event_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    event_type = models.CharField(max_length=100, db_index=True)
    idempotency_key = models.CharField(max_length=180, unique=True)
    aggregate_reference = models.CharField(max_length=100, db_index=True)
    schema_version = models.PositiveSmallIntegerField(default=1)
    correlation_id = models.CharField(max_length=100, blank=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(
        max_length=20,
        choices=(
            ("pending", "Pending"),
            ("processing", "Processing"),
            ("dispatched", "Dispatched"),
            ("failed", "Failed"),
            ("dead_letter", "Dead letter"),
        ),
        default="pending",
        db_index=True,
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(db_index=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=80, blank=True)

    class Meta:
        indexes = (models.Index(fields=("status", "available_at")),)
