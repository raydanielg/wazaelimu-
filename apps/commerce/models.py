import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

ORDER_STATUSES = (
    ("draft", "Draft"),
    ("pending_payment", "Pending payment"),
    ("paid", "Paid"),
    ("failed", "Failed"),
    ("expired", "Expired"),
    ("cancelled", "Cancelled"),
    ("partially_refunded", "Partially refunded"),
    ("refunded", "Refunded"),
    ("disputed", "Disputed"),
)


class CommerceModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AppendOnlyCommerceModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.pk and type(self)._default_manager.filter(pk=self.pk).exists():
            raise ValueError("Commerce history records are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Commerce history records cannot be deleted.")


class PricingQuote(CommerceModel):
    quote_reference = models.CharField(max_length=32, unique=True, db_index=True)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="commerce_quotes"
    )
    resource_reference = models.UUIDField(db_index=True)
    currency = models.CharField(max_length=3)
    subtotal_amount = models.DecimalField(max_digits=14, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2)
    calculation_version = models.PositiveSmallIntegerField(default=1)
    pricing_snapshot = models.JSONField(default=dict)
    discount_snapshot = models.JSONField(default=dict, blank=True)
    finance_policy_reference = models.CharField(max_length=120, blank=True)
    finance_policy_snapshot = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=24,
        choices=(
            ("quoted", "Quoted"),
            ("confirmed", "Confirmed"),
            ("expired", "Expired"),
            ("superseded", "Superseded"),
        ),
        default="quoted",
        db_index=True,
    )
    quoted_at = models.DateTimeField()
    expires_at = models.DateTimeField(db_index=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("customer", "status", "expires_at")),)
        constraints = (
            models.CheckConstraint(condition=models.Q(subtotal_amount__gte=0), name="commerce_quote_subtotal_nonnegative"),
            models.CheckConstraint(condition=models.Q(discount_amount__gte=0), name="commerce_quote_discount_nonnegative"),
            models.CheckConstraint(condition=models.Q(total_amount__gte=0), name="commerce_quote_total_nonnegative"),
        )

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self)._default_manager.filter(pk=self.pk).first()
            if previous and previous.status == "confirmed":
                immutable = (
                    "customer_id",
                    "resource_reference",
                    "currency",
                    "subtotal_amount",
                    "discount_amount",
                    "total_amount",
                    "calculation_version",
                    "pricing_snapshot",
                    "discount_snapshot",
                    "finance_policy_reference",
                    "finance_policy_snapshot",
                    "quoted_at",
                    "expires_at",
                )
                if any(getattr(previous, name) != getattr(self, name) for name in immutable):
                    raise ValueError("A confirmed quote's commercial data is immutable.")
        return super().save(*args, **kwargs)


class CheckoutSession(CommerceModel):
    public_reference = models.CharField(max_length=32, unique=True, db_index=True)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="commerce_checkouts"
    )
    resource_reference = models.UUIDField(db_index=True)
    quote = models.ForeignKey(
        PricingQuote, null=True, blank=True, on_delete=models.PROTECT, related_name="checkouts"
    )
    status = models.CharField(
        max_length=24,
        choices=(
            ("initialized", "Initialized"),
            ("quoted", "Quoted"),
            ("order_created", "Order created"),
            ("expired", "Expired"),
            ("cancelled", "Cancelled"),
            ("failed", "Failed"),
        ),
        default="initialized",
        db_index=True,
    )
    idempotency_key = models.CharField(max_length=128)
    expires_at = models.DateTimeField(db_index=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("customer", "idempotency_key"), name="commerce_checkout_idempotency_unique"
            ),
        )
        indexes = (models.Index(fields=("customer", "status", "created_at")),)


class Order(CommerceModel):
    order_reference = models.CharField(max_length=32, unique=True, db_index=True)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="commerce_orders"
    )
    checkout_session = models.OneToOneField(
        CheckoutSession, on_delete=models.PROTECT, related_name="order"
    )
    quote = models.OneToOneField(
        PricingQuote, on_delete=models.PROTECT, related_name="order"
    )
    currency = models.CharField(max_length=3)
    subtotal_amount = models.DecimalField(max_digits=14, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(
        max_length=24, choices=ORDER_STATUSES, default="draft", db_index=True
    )
    customer_snapshot = models.JSONField(default=dict)
    placed_at = models.DateTimeField(null=True, blank=True)
    pending_payment_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    expired_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    partially_refunded_at = models.DateTimeField(null=True, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)
    disputed_at = models.DateTimeField(null=True, blank=True)
    completed_refund_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    reconciliation_required = models.BooleanField(default=False, db_index=True)

    class Meta:
        indexes = (
            models.Index(fields=("customer", "created_at")),
            models.Index(fields=("status", "updated_at")),
        )
        constraints = (
            models.CheckConstraint(condition=models.Q(subtotal_amount__gte=0), name="commerce_order_subtotal_nonnegative"),
            models.CheckConstraint(condition=models.Q(discount_amount__gte=0), name="commerce_order_discount_nonnegative"),
            models.CheckConstraint(condition=models.Q(total_amount__gte=0), name="commerce_order_total_nonnegative"),
            models.CheckConstraint(condition=models.Q(completed_refund_amount__gte=0), name="commerce_order_refund_nonnegative"),
        )

    def clean(self):
        if self.subtotal_amount - self.discount_amount != self.total_amount:
            raise ValidationError("Order total must equal subtotal less discount.")
        if self.discount_amount > self.subtotal_amount:
            raise ValidationError("Discount cannot exceed subtotal.")

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self)._default_manager.filter(pk=self.pk).first()
            if previous:
                immutable = (
                    "order_reference",
                    "customer_id",
                    "checkout_session_id",
                    "quote_id",
                    "currency",
                    "subtotal_amount",
                    "discount_amount",
                    "total_amount",
                    "customer_snapshot",
                )
                if any(getattr(previous, name) != getattr(self, name) for name in immutable):
                    raise ValueError("Order commercial snapshots are immutable.")
        return super().save(*args, **kwargs)


class OrderItem(AppendOnlyCommerceModel):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="items")
    line_reference = models.CharField(max_length=32, unique=True, db_index=True)
    line_type = models.CharField(max_length=24, default="resource")
    resource_reference = models.UUIDField(db_index=True)
    resource_version_reference = models.UUIDField(null=True, blank=True)
    quantity = models.PositiveSmallIntegerField(default=1)
    resource_title_snapshot = models.CharField(max_length=240)
    resource_type_snapshot = models.CharField(max_length=100)
    owner_type_snapshot = models.CharField(max_length=40)
    owner_reference = models.UUIDField()
    creator_reference = models.UUIDField(null=True, blank=True)
    creator_display_name_snapshot = models.CharField(max_length=180, blank=True)
    publisher_reference = models.UUIDField(null=True, blank=True)
    publisher_name_snapshot = models.CharField(max_length=180, blank=True)
    original_unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    final_unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    line_subtotal = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3)
    pricing_snapshot = models.JSONField(default=dict)
    commission_policy_reference = models.CharField(max_length=120, blank=True)
    commission_policy_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = (
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="commerce_order_item_quantity_positive"),
            models.CheckConstraint(condition=models.Q(original_unit_price__gte=0), name="commerce_order_item_price_nonnegative"),
            models.CheckConstraint(condition=models.Q(discount_amount__gte=0), name="commerce_order_item_discount_nonnegative"),
            models.UniqueConstraint(fields=("order", "resource_reference"), name="commerce_order_resource_unique"),
        )
        indexes = (models.Index(fields=("order", "created_at")),)

    def clean(self):
        if self.discount_amount > self.original_unit_price:
            raise ValidationError("Item discount cannot exceed original price.")
        if self.original_unit_price - self.discount_amount != self.final_unit_price:
            raise ValidationError("Final item price does not reconcile.")
        if self.final_unit_price * self.quantity != self.line_subtotal:
            raise ValidationError("Line subtotal does not reconcile.")


class OrderStatusHistory(AppendOnlyCommerceModel):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="status_history")
    previous_status = models.CharField(max_length=24, blank=True)
    new_status = models.CharField(max_length=24, choices=ORDER_STATUSES)
    transition_reason = models.CharField(max_length=160, blank=True)
    actor_type = models.CharField(max_length=24, default="system")
    actor_reference = models.CharField(max_length=120, blank=True)
    source_event_id = models.UUIDField(null=True, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    occurred_at = models.DateTimeField(db_index=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("source_event_id",), condition=models.Q(source_event_id__isnull=False),
                name="commerce_history_source_event_unique",
            ),
        )
        indexes = (models.Index(fields=("order", "occurred_at")),)


class OrderPaymentReference(CommerceModel):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="payment_references")
    payment_attempt_reference = models.CharField(max_length=120, unique=True)
    attempt_sequence = models.PositiveSmallIntegerField()
    reference_status = models.CharField(max_length=24, default="initiated", db_index=True)
    initiated_at = models.DateTimeField()
    last_status_sync_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(fields=("order", "attempt_sequence"), name="commerce_payment_attempt_sequence_unique"),
        )
        indexes = (models.Index(fields=("order", "reference_status")),)


class PaymentStatusEvent(AppendOnlyCommerceModel):
    """Evidence envelope for canonical events already authenticated by Payments."""

    source_event_id = models.UUIDField(unique=True)
    order = models.ForeignKey(
        Order, null=True, blank=True, on_delete=models.PROTECT, related_name="payment_events"
    )
    payment_attempt_reference = models.CharField(max_length=120, blank=True)
    event_type = models.CharField(max_length=40)
    amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True)
    outcome = models.CharField(max_length=32, db_index=True)
    occurred_at = models.DateTimeField(db_index=True)
    safe_metadata = models.JSONField(default=dict, blank=True)


class CommerceOutboxEvent(CommerceModel):
    event_id = models.UUIDField(default=uuid.uuid4, unique=True)
    event_type = models.CharField(max_length=100, db_index=True)
    schema_version = models.PositiveSmallIntegerField(default=1)
    idempotency_key = models.CharField(max_length=160, unique=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    order = models.ForeignKey(
        Order, null=True, blank=True, on_delete=models.PROTECT, related_name="outbox_events"
    )
    payload = models.JSONField(default=dict)
    status = models.CharField(
        max_length=20,
        choices=(("pending", "Pending"), ("dispatched", "Dispatched"), ("failed", "Failed")),
        default="pending",
        db_index=True,
    )
    dispatch_attempts = models.PositiveSmallIntegerField(default=0)
    occurred_at = models.DateTimeField(db_index=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=60, blank=True)

    class Meta:
        indexes = (models.Index(fields=("status", "occurred_at")),)


class Receipt(AppendOnlyCommerceModel):
    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name="receipt")
    receipt_reference = models.CharField(max_length=32, unique=True)
    receipt_number = models.CharField(max_length=40, unique=True)
    receipt_status = models.CharField(max_length=20, default="issued")
    customer_snapshot = models.JSONField(default=dict)
    item_snapshot = models.JSONField(default=list)
    subtotal_amount = models.DecimalField(max_digits=14, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=14, decimal_places=2)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3)
    issued_at = models.DateTimeField(db_index=True)


class DiscountCampaign(CommerceModel):
    campaign_code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=160)
    discount_type = models.CharField(
        max_length=24,
        choices=(("percentage", "Percentage"), ("fixed_amount", "Fixed amount")),
    )
    discount_value = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, blank=True)
    status = models.CharField(
        max_length=16,
        choices=(("draft", "Draft"), ("active", "Active"), ("archived", "Archived")),
        default="draft",
        db_index=True,
    )
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    maximum_discount_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    minimum_order_value = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_redemption_limit = models.PositiveIntegerField(null=True, blank=True)
    per_customer_redemption_limit = models.PositiveSmallIntegerField(default=1)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    eligibility_rules = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = (
            models.CheckConstraint(condition=models.Q(discount_value__gt=0), name="commerce_campaign_discount_positive"),
            models.CheckConstraint(condition=models.Q(minimum_order_value__gte=0), name="commerce_campaign_minimum_nonnegative"),
        )

    def clean(self):
        if self.discount_type == "percentage" and self.discount_value > 100:
            raise ValidationError("Percentage discounts cannot exceed 100.")
        if self.discount_type == "fixed_amount" and not self.currency:
            raise ValidationError("Fixed amount campaigns require a currency.")
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError("Campaign end must be after its start.")
        if self.status == "active" and not (self.approved_by_id and self.approved_at):
            raise ValidationError("A campaign must be approved before activation.")

    def save(self, *args, **kwargs):
        self.campaign_code = self.campaign_code.strip().upper()
        self.currency = self.currency.upper()
        self.full_clean()
        return super().save(*args, **kwargs)


class Coupon(CommerceModel):
    campaign = models.ForeignKey(DiscountCampaign, on_delete=models.PROTECT, related_name="coupons")
    normalized_code = models.CharField(max_length=80, unique=True)
    display_code = models.CharField(max_length=80)
    status = models.CharField(
        max_length=16, choices=(("active", "Active"), ("inactive", "Inactive")), default="inactive"
    )
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    maximum_redemptions = models.PositiveIntegerField(null=True, blank=True)
    per_customer_limit = models.PositiveSmallIntegerField(default=1)

    def save(self, *args, **kwargs):
        self.normalized_code = self.normalized_code.strip().upper()
        self.display_code = self.display_code.strip()
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError("Coupon end must be after its start.")
        if self.status == "active" and self.campaign.status != "active":
            raise ValidationError("Coupon requires an active campaign.")
        if self.per_customer_limit < 1:
            raise ValidationError("Coupon customer limit must be positive.")
        super().save(*args, **kwargs)


class CouponRedemption(AppendOnlyCommerceModel):
    coupon = models.ForeignKey(Coupon, on_delete=models.PROTECT, related_name="redemptions")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="coupon_redemptions")
    discount_amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(
        max_length=16,
        choices=(("reserved", "Reserved"), ("redeemed", "Redeemed"), ("reversed", "Reversed")),
        default="reserved",
        db_index=True,
    )
    redeemed_at = models.DateTimeField(null=True, blank=True)
    reversed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(fields=("coupon", "order"), name="commerce_coupon_order_unique"),
            models.CheckConstraint(condition=models.Q(discount_amount__gte=0), name="commerce_coupon_discount_nonnegative"),
        )
