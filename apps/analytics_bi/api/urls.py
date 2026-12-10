from django.urls import path

from apps.analytics_bi.api.views import (
    AdminAnalyticsView,
    CreatorAnalyticsView,
    ReportCatalogView,
    ReportRunDetailView,
    ReportRunView,
    TrendingConfigurationView,
    TrendingHistoryView,
    TrendingView,
)

urlpatterns = [
    path("trending/", TrendingView.as_view(), name="trending"),
    path(
        "trending/resources/<uuid:resource_id>/history/",
        TrendingHistoryView.as_view(),
        name="trending-resource-history",
    ),
    path(
        "admin/analytics/<str:report_key>/",
        AdminAnalyticsView.as_view(),
        name="admin-analytics-report",
    ),
    path("admin/analytics/reports/", ReportCatalogView.as_view(), name="analytics-reports"),
    path(
        "admin/analytics/reports/<str:report_key>/run/",
        ReportRunView.as_view(),
        name="analytics-report-run",
    ),
    path(
        "admin/analytics/report-runs/<uuid:run_id>/",
        ReportRunDetailView.as_view(),
        name="analytics-report-run-detail",
    ),
    path(
        "admin/analytics/trending/configuration/",
        TrendingConfigurationView.as_view(),
        name="trending-configuration",
    ),
    path("creator/analytics/overview/", CreatorAnalyticsView.as_view(), name="creator-analytics"),
]
