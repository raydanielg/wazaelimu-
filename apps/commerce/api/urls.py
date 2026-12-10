from django.urls import path

from apps.commerce.api.views import (
    CheckoutCancelView,
    CheckoutConfirmView,
    CheckoutDetailView,
    CheckoutQuoteView,
    CheckoutView,
    CustomerOrderDetailView,
    CustomerOrderHistoryView,
    CustomerOrderListView,
    CustomerOrderReceiptView,
    CustomerPaymentStatusView,
)

urlpatterns = [
    path("checkout/", CheckoutView.as_view(), name="commerce-checkout"),
    path("checkout/<str:reference>/", CheckoutDetailView.as_view(), name="commerce-checkout-detail"),
    path("checkout/<str:reference>/quote/", CheckoutQuoteView.as_view(), name="commerce-checkout-quote"),
    path("checkout/<str:reference>/confirm/", CheckoutConfirmView.as_view(), name="commerce-checkout-confirm"),
    path("checkout/<str:reference>/cancel/", CheckoutCancelView.as_view(), name="commerce-checkout-cancel"),
    path("orders/", CustomerOrderListView.as_view(), name="commerce-order-list"),
    path("orders/<str:reference>/", CustomerOrderDetailView.as_view(), name="commerce-order-detail"),
    path("orders/<str:reference>/history/", CustomerOrderHistoryView.as_view(), name="commerce-order-history"),
    path("orders/<str:reference>/receipt/", CustomerOrderReceiptView.as_view(), name="commerce-order-receipt"),
    path("orders/<str:reference>/payment-status/", CustomerPaymentStatusView.as_view(), name="commerce-payment-status"),
]
