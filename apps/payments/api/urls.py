from django.urls import path

from apps.payments.api.views import (
    InternalPaymentAttemptCreateView,
    PaymentAttemptCreateView,
    PaymentAttemptDetailView,
    PaymentAttemptRefreshView,
    PaymentMethodsView,
    ProviderWebhookView,
)

urlpatterns = [
    path("methods/", PaymentMethodsView.as_view(), name="payment-methods"),
    path("attempts/", PaymentAttemptCreateView.as_view(), name="payment-attempt-create"),
    path(
        "attempts/<str:reference>/",
        PaymentAttemptDetailView.as_view(),
        name="payment-attempt-detail",
    ),
    path(
        "attempts/<str:reference>/refresh-status/",
        PaymentAttemptRefreshView.as_view(),
        name="payment-attempt-refresh",
    ),
    path(
        "internal/attempts/",
        InternalPaymentAttemptCreateView.as_view(),
        name="payment-internal-attempt-create",
    ),
    path(
        "webhooks/<slug:provider_code>/<slug:account_code>/",
        ProviderWebhookView.as_view(),
        name="payment-provider-webhook",
    ),
]
