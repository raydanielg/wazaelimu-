from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.commerce.api.serializers import (
    CheckoutCancelResponseSerializer,
    CheckoutCreateSerializer,
    CheckoutSerializer,
    OrderHistorySerializer,
    OrderSerializer,
    PaymentStatusResponseSerializer,
    ReceiptResponseSerializer,
)
from apps.commerce.integrations.payment_adapter import PaymentAdapter
from apps.commerce.models import CheckoutSession, Order
from apps.commerce.services.checkout_service import CheckoutService
from apps.commerce.services.order_cancellation_service import OrderCancellationService
from apps.commerce.services.order_creation_service import OrderCreationService
from apps.commerce.services.receipt_service import ReceiptService
from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.notifications.adapters.authorization.module_03_adapter import Module03AuthorizationAdapter


def require_permission(request, permission_code):
    if not Module03AuthorizationAdapter().has_permission(
        request.user, permission_code, request
    ):
        raise PermissionDenied("Permission denied.")


class CheckoutView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=CheckoutCreateSerializer, responses={201: CheckoutSerializer})
    def post(self, request):
        require_permission(request, "commerce.checkout.create")
        serializer = CheckoutCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        idempotency_key = (
            serializer.validated_data.get("idempotency_key")
            or request.headers.get("Idempotency-Key", "")
        )
        session = CheckoutService().create(
            customer=request.user,
            resource_reference=serializer.validated_data["resource_reference"],
            idempotency_key=idempotency_key,
        )
        return success_response(
            CheckoutSerializer(session).data,
            status_code=status.HTTP_201_CREATED,
            request=request,
        )


class CheckoutDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: CheckoutSerializer})
    def get(self, request, reference):
        require_permission(request, "commerce.checkout.create")
        session = get_object_or_404(
            CheckoutSession, customer=request.user, public_reference=reference
        )
        return success_response(CheckoutSerializer(session).data, request=request)


class CheckoutQuoteView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=None, responses={200: CheckoutSerializer})
    def post(self, request, reference):
        require_permission(request, "commerce.checkout.create")
        session = CheckoutService().refresh_quote(
            customer=request.user, session_reference=reference
        )
        return success_response(CheckoutSerializer(session).data, request=request)


class CheckoutConfirmView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=None, responses={201: OrderSerializer})
    def post(self, request, reference):
        require_permission(request, "commerce.checkout.create")
        order = OrderCreationService().confirm(
            customer=request.user, session_reference=reference, actor=request.user
        )
        return success_response(
            OrderSerializer(order).data,
            message="Order created. Payment initiation is processed separately.",
            status_code=status.HTTP_201_CREATED,
            request=request,
        )


class CheckoutCancelView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=None, responses={200: CheckoutCancelResponseSerializer})
    def post(self, request, reference):
        require_permission(request, "commerce.checkout.cancel_own")
        session = get_object_or_404(
            CheckoutSession, customer=request.user, public_reference=reference
        )
        order = OrderCancellationService().cancel_checkout(
            customer=request.user, session=session
        )
        return success_response(
            {"checkout_reference": reference, "order_reference": order.order_reference if order else None},
            request=request,
        )


class CustomerOrderListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: OrderSerializer(many=True)})
    def get(self, request):
        require_permission(request, "commerce.orders.read_own")
        queryset = (
            Order.objects.filter(customer=request.user)
            .prefetch_related("items")
            .order_by("-created_at")
        )
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(OrderSerializer(page, many=True).data)


class CustomerOrderDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: OrderSerializer})
    def get(self, request, reference):
        require_permission(request, "commerce.orders.read_own")
        order = get_object_or_404(
            Order.objects.prefetch_related("items"),
            customer=request.user,
            order_reference=reference,
        )
        return success_response(OrderSerializer(order).data, request=request)


class CustomerOrderHistoryView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: OrderHistorySerializer(many=True)})
    def get(self, request, reference):
        require_permission(request, "commerce.orders.read_own")
        order = get_object_or_404(
            Order, customer=request.user, order_reference=reference
        )
        return success_response(
            OrderHistorySerializer(order.status_history.order_by("occurred_at"), many=True).data,
            request=request,
        )


class CustomerOrderReceiptView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: ReceiptResponseSerializer})
    def get(self, request, reference):
        require_permission(request, "commerce.orders.read_own")
        order = get_object_or_404(
            Order.objects.prefetch_related("items"),
            customer=request.user,
            order_reference=reference,
        )
        receipt = ReceiptService().issue(order)
        return success_response(
            {
                "receipt_reference": receipt.receipt_reference,
                "receipt_number": receipt.receipt_number,
                "issued_at": receipt.issued_at,
                "customer": receipt.customer_snapshot,
                "items": receipt.item_snapshot,
                "subtotal_amount": receipt.subtotal_amount,
                "discount_amount": receipt.discount_amount,
                "total_amount": receipt.total_amount,
                "currency": receipt.currency,
                "document_type": "purchase_receipt_not_tax_invoice",
            },
            request=request,
        )


class CustomerPaymentStatusView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: PaymentStatusResponseSerializer})
    def get(self, request, reference):
        require_permission(request, "commerce.orders.read_own")
        order = get_object_or_404(
            Order.objects.prefetch_related("payment_references"),
            customer=request.user,
            order_reference=reference,
        )
        attempts = []
        for payment in order.payment_references.all():
            safe_status = PaymentAdapter().get_safe_status(payment.payment_attempt_reference)
            attempts.append({"attempt_sequence": payment.attempt_sequence, "status": safe_status})
        return success_response(
            {"order_reference": order.order_reference, "order_status": order.status, "attempts": attempts},
            request=request,
        )
