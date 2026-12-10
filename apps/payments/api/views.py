import hmac

from django.conf import settings
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.common.exceptions import DomainError
from apps.common.responses.standard import success_response
from apps.notifications.adapters.authorization.module_03_adapter import (
    Module03AuthorizationAdapter,
)
from apps.payments.api.serializers import (
    InternalPaymentInitiationSerializer,
    PaymentAttemptSerializer,
    PaymentInitiationSerializer,
    PaymentMethodSerializer,
    WebhookAcceptedSerializer,
)
from apps.payments.models import PaymentAttempt
from apps.payments.services.payment_initiation_service import PaymentInitiationService
from apps.payments.services.payment_status_inquiry_service import PaymentStatusInquiryService
from apps.payments.services.provider_registry_service import ProviderRegistryService
from apps.payments.services.webhook_ingestion_service import WebhookIngestionService


def require_payment_permission(request, code):
    if not Module03AuthorizationAdapter().has_permission(request.user, code, request):
        raise PermissionDenied("Permission denied.")


class PaymentMethodsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: PaymentMethodSerializer(many=True)})
    def get(self, request):
        require_payment_permission(request, "payments.methods.read")
        currency = request.query_params.get("currency", "").upper() or None
        methods = ProviderRegistryService().active_methods(currency=currency)
        return success_response(PaymentMethodSerializer(methods, many=True).data, request=request)


class PaymentAttemptCreateView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "payments_initiation"

    @extend_schema(request=PaymentInitiationSerializer, responses={201: PaymentAttemptSerializer})
    def post(self, request):
        require_payment_permission(request, "payments.attempts.create_own")
        serializer = PaymentInitiationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        key = serializer.validated_data.get("idempotency_key") or request.headers.get(
            "Idempotency-Key", ""
        )
        from apps.commerce.models import Order

        order = Order.objects.filter(
            order_reference=serializer.validated_data["order_reference"],
            customer=request.user,
        ).first()
        if order is None:
            raise DomainError(
                "Order was not found.", code="PAYMENT_ORDER_NOT_ELIGIBLE", status_code=404
            )
        attempt = PaymentInitiationService().initiate(
            order_reference=order.order_reference,
            customer_reference=request.user.pk,
            amount=order.total_amount,
            currency=order.currency,
            payment_method_reference=serializer.validated_data[
                "payment_method_reference"
            ],
            idempotency_key=key,
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return success_response(
            PaymentAttemptSerializer(attempt).data,
            status_code=status.HTTP_201_CREATED,
            request=request,
        )


class PaymentAttemptDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: PaymentAttemptSerializer})
    def get(self, request, reference):
        require_payment_permission(request, "payments.attempts.read_own")
        attempt = PaymentAttempt.objects.filter(
            public_reference=reference,
            customer_reference=request.user.pk,
        ).first()
        if attempt is None:
            raise DomainError("Payment attempt was not found.", code="NOT_FOUND", status_code=404)
        return success_response(PaymentAttemptSerializer(attempt).data, request=request)


class PaymentAttemptRefreshView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "payments_status"

    @extend_schema(request=None, responses={200: PaymentAttemptSerializer})
    def post(self, request, reference):
        require_payment_permission(request, "payments.attempts.refresh_own")
        attempt = PaymentStatusInquiryService().query(
            attempt_reference=reference,
            customer_reference=request.user.pk,
        )
        return success_response(PaymentAttemptSerializer(attempt).data, request=request)


class InternalPaymentAttemptCreateView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=InternalPaymentInitiationSerializer,
        responses={201: PaymentAttemptSerializer},
    )
    def post(self, request):
        expected = getattr(settings, "PAYMENTS_COMMERCE_SERVICE_TOKEN", "")
        supplied = request.headers.get("X-Service-Token", "")
        if not expected or not hmac.compare_digest(str(supplied), str(expected)):
            raise PermissionDenied("Payment service authentication failed.")
        serializer = InternalPaymentInitiationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        attempt = PaymentInitiationService().initiate(
            **serializer.validated_data,
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return success_response(
            PaymentAttemptSerializer(attempt).data,
            status_code=status.HTTP_201_CREATED,
            request=request,
        )


class ProviderWebhookView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "payments_webhook"

    @extend_schema(request=None, responses={202: WebhookAcceptedSerializer})
    def post(self, request, provider_code, account_code):
        event, created = WebhookIngestionService().receive(
            provider_code=provider_code,
            account_code=account_code,
            raw_body=request.body,
            headers=request.headers,
            correlation_id=getattr(request, "correlation_id", ""),
        )
        if created:
            from apps.payments.tasks.webhook_tasks import process_webhook_event_task

            transaction.on_commit(lambda: process_webhook_event_task.delay(str(event.pk)))
        return success_response(
            {
                "received": True,
                "duplicate": not created,
                "event_reference": event.pk,
            },
            status_code=status.HTTP_202_ACCEPTED,
            request=request,
        )
