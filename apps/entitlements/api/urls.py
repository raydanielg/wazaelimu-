from django.urls import path

from apps.entitlements.api.views import (
    AccessCheckView,
    AdminEntitlementActionView,
    AdminEntitlementDetailView,
    AdminEntitlementEventsView,
    AdminEntitlementExceptionsView,
    AdminEntitlementListView,
    AdminExceptionResolveView,
    InternalAccessDecisionView,
    InternalPaymentCapturedView,
    InternalRefundCompletedView,
    InternalResourceRestrictedView,
    MyEntitlementDetailView,
    MyEntitlementHistoryView,
    MyEntitlementListView,
    MyLibraryDetailView,
    MyLibraryListView,
)

urlpatterns = [
    path("me/library/", MyLibraryListView.as_view(), name="my-library"),
    path("me/library/<uuid:entry_id>/", MyLibraryDetailView.as_view(), name="my-library-detail"),
    path("me/entitlements/", MyEntitlementListView.as_view(), name="my-entitlements"),
    path(
        "me/entitlements/<uuid:entitlement_id>/history/",
        MyEntitlementHistoryView.as_view(),
        name="my-entitlement-history",
    ),
    path(
        "me/entitlements/<uuid:entitlement_id>/",
        MyEntitlementDetailView.as_view(),
        name="my-entitlement-detail",
    ),
    path(
        "resources/<uuid:resource_id>/access-check/",
        AccessCheckView.as_view(),
        name="entitlement-access-check",
    ),
    path(
        "internal/entitlements/events/payment-captured/",
        InternalPaymentCapturedView.as_view(),
        name="entitlement-payment-captured",
    ),
    path(
        "internal/entitlements/events/refund-completed/",
        InternalRefundCompletedView.as_view(),
        name="entitlement-refund-completed",
    ),
    path(
        "internal/entitlements/events/resource-restricted/",
        InternalResourceRestrictedView.as_view(),
        name="entitlement-resource-restricted",
    ),
    path(
        "internal/entitlements/access-decision/",
        InternalAccessDecisionView.as_view(),
        name="entitlement-internal-access-decision",
    ),
    path("admin/entitlements/", AdminEntitlementListView.as_view(), name="admin-entitlements"),
    path(
        "admin/entitlements/events/",
        AdminEntitlementEventsView.as_view(),
        name="admin-entitlement-events",
    ),
    path(
        "admin/entitlements/exceptions/<uuid:exception_id>/resolve/",
        AdminExceptionResolveView.as_view(),
        name="admin-entitlement-exception-resolve",
    ),
    path(
        "admin/entitlements/exceptions/",
        AdminEntitlementExceptionsView.as_view(),
        name="admin-entitlement-exceptions",
    ),
    path(
        "admin/entitlements/<uuid:entitlement_id>/",
        AdminEntitlementDetailView.as_view(),
        name="admin-entitlement-detail",
    ),
    path(
        "admin/entitlements/<uuid:entitlement_id>/<slug:action>/",
        AdminEntitlementActionView.as_view(),
        name="admin-entitlement-action",
    ),
]
