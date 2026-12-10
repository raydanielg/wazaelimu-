from rest_framework import serializers

from apps.commerce.models import CheckoutSession, Order, OrderItem, OrderStatusHistory, PricingQuote


class CheckoutCreateSerializer(serializers.Serializer):
    resource_reference = serializers.UUIDField()
    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=False)


class QuoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = PricingQuote
        fields = (
            "quote_reference",
            "currency",
            "subtotal_amount",
            "discount_amount",
            "total_amount",
            "pricing_snapshot",
            "status",
            "quoted_at",
            "expires_at",
        )


class CheckoutSerializer(serializers.ModelSerializer):
    quote = QuoteSerializer(read_only=True)

    class Meta:
        model = CheckoutSession
        fields = ("public_reference", "resource_reference", "status", "quote", "expires_at")


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = (
            "line_reference",
            "resource_reference",
            "resource_version_reference",
            "quantity",
            "resource_title_snapshot",
            "resource_type_snapshot",
            "creator_display_name_snapshot",
            "publisher_name_snapshot",
            "original_unit_price",
            "discount_amount",
            "final_unit_price",
            "line_subtotal",
            "currency",
        )


class OrderHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderStatusHistory
        fields = (
            "previous_status",
            "new_status",
            "transition_reason",
            "occurred_at",
        )


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = (
            "order_reference",
            "currency",
            "subtotal_amount",
            "discount_amount",
            "total_amount",
            "status",
            "placed_at",
            "paid_at",
            "completed_refund_amount",
            "items",
        )


class CheckoutCancelResponseSerializer(serializers.Serializer):
    checkout_reference = serializers.CharField()
    order_reference = serializers.CharField(allow_null=True)


class ReceiptResponseSerializer(serializers.Serializer):
    receipt_reference = serializers.CharField()
    receipt_number = serializers.CharField()
    issued_at = serializers.DateTimeField()
    customer = serializers.JSONField()
    items = serializers.JSONField()
    subtotal_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    discount_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    total_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    currency = serializers.CharField(max_length=3)
    document_type = serializers.CharField()


class PaymentAttemptStatusSerializer(serializers.Serializer):
    attempt_sequence = serializers.IntegerField()
    status = serializers.JSONField()


class PaymentStatusResponseSerializer(serializers.Serializer):
    order_reference = serializers.CharField()
    order_status = serializers.CharField()
    attempts = PaymentAttemptStatusSerializer(many=True)
