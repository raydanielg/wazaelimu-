from django.urls import path

from apps.communication_orchestration.api.views import (
    AdminExceptionListView,
    AdminExecutionListView,
    AdminIntegrationStatusView,
    AdminIntentListView,
    AdminIntentRetryView,
    AdminWorkflowDetailView,
    AdminWorkflowListView,
    AdminWorkflowStateView,
    InternalEventIngestView,
)

urlpatterns = [
    path("internal/communication/events/", InternalEventIngestView.as_view()),
    path("admin/communication/workflows/", AdminWorkflowListView.as_view()),
    path(
        "admin/communication/workflows/<uuid:workflow_id>/",
        AdminWorkflowDetailView.as_view(),
    ),
    path(
        "admin/communication/workflows/<uuid:workflow_id>/<str:action>/",
        AdminWorkflowStateView.as_view(),
    ),
    path("admin/communication/executions/", AdminExecutionListView.as_view()),
    path("admin/communication/intents/", AdminIntentListView.as_view()),
    path(
        "admin/communication/intents/<uuid:intent_id>/retry/",
        AdminIntentRetryView.as_view(),
    ),
    path("admin/communication/exceptions/", AdminExceptionListView.as_view()),
    path("admin/communication/integration-status/", AdminIntegrationStatusView.as_view()),
]
