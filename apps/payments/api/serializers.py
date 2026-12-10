from rest_framework import serializers

from apps.payments.models import PaymentAttempt, PaymentMethodDefinition


class PaymentInitiationSerializer(serializers.Serializer):
    order_reference = serializers.CharField(max_length=40)
    payment_method_reference = serializers.UUIDField()
    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=False)


class InternalPaymentInitiationSerializer(serializers.Serializer):
    order_reference = serializers.CharField(max_length=40)
    customer_reference = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    currency = serializers.CharField(min_length=3, max_length=3)
    payment_method_reference = serializers.UUIDField()
    idempotency_key = serializers.CharField(max_length=128)


class PaymentMethodSerializer(serializers.ModelSerializer):
    reference = serializers.UUIDField(source="id", read_only=True)

    class Meta:
        model = PaymentMethodDefinition
        fields = (
            "reference",
            "method_code",
            "display_name",
            "currency_codes",
            "country_codes",
            "customer_action_type",
        )


class PaymentAttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentAttempt
        fields = (
            "public_reference",
            "order_reference",
            "amount",
            "currency",
            "status",
            "customer_action",
            "provider_expiry_at",
            "safe_failure_message",
            "created_at",
        )
        read_only_fields = fields


class WebhookAcceptedSerializer(serializers.Serializer):
    received = serializers.BooleanField()
    duplicate = serializers.BooleanField()
    event_reference = serializers.UUIDField()
