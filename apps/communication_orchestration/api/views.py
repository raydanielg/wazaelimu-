import hashlib
import hmac
import time

from django.conf import settings
from django.db.models import Count, Min
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.access_control.services.authorization_service import AuthorizationService
from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.communication_orchestration.api.serializers import (
    ExecutionSerializer,
    InboxExceptionSerializer,
    IntentSerializer,
    InternalEventSerializer,
    WorkflowActionSerializer,
    WorkflowCreateSerializer,
    WorkflowSerializer,
    WorkflowUpdateSerializer,
)
from apps.communication_orchestration.models import (
    CommunicationIntent,
    CommunicationWorkflow,
    CommunicationWorkflowAuditEvent,
    WorkflowEventInbox,
    WorkflowExecution,
)
from apps.communication_orchestration.services.engine import (
    CommunicationEventIngestionService,
)
from apps.communication_orchestration.services.intents import CommunicationIntentService
from apps.communication_orchestration.services.workflows import (
    CommunicationWorkflowService,
)


def require(request, permission):
    if not AuthorizationService().has_permission(request.user, permission, context=request):
        raise PermissionDenied("Permission denied.")


class InternalEventIngestView(APIView):
    serializer_class = InternalEventSerializer
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "communication_internal"

    def post(self, request):
        serializer = InternalEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        secrets = getattr(settings, "COMMUNICATION_EVENT_SOURCE_SECRETS", {})
        secret = secrets.get(data["source_module"]) if isinstance(secrets, dict) else None
        timestamp = request.headers.get("X-Communication-Timestamp", "")
        signature = request.headers.get("X-Communication-Signature", "")
        try:
            timestamp_value = int(timestamp)
        except (TypeError, ValueError):
            timestamp_value = 0
        if (
            not secret
            or abs(time.time() - timestamp_value) > 300
            or not signature.startswith("sha256=")
        ):
            raise PermissionDenied("Service authentication failed.")
        expected = hmac.new(
            str(secret).encode(),
            timestamp.encode() + b"." + request.body,
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, signature[7:]):
            raise PermissionDenied("Service authentication failed.")
        inbox, created = CommunicationEventIngestionService().ingest_payment_event(
            source_event_id=data["source_event_id"],
            event_type=data["event_type"],
            correlation_id=getattr(request, "correlation_id", "") or "",
        )
        return success_response(
            {
                "event_id": str(inbox.source_event_id),
                "status": inbox.status,
                "duplicate": not created,
            },
            status_code=202,
            request=request,
        )


class AdminWorkflowListView(APIView):
    serializer_class = WorkflowSerializer
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        require(request, "communication.admin.read")
        rows = CommunicationWorkflow.objects.order_by("workflow_key")
        page = StandardResultsPagination()
        items = page.paginate_queryset(rows, request, view=self)
        return page.get_paginated_response(WorkflowSerializer(items, many=True).data)

    def post(self, request):
        require(request, "communication.admin.manage")
        serializer = WorkflowCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        workflow = CommunicationWorkflowService().create(
            actor=request.user,
            data=serializer.validated_data,
            correlation_id=getattr(request, "correlation_id", "") or "",
        )
        return success_response(
            WorkflowSerializer(workflow).data, status_code=201, request=request
        )


class AdminWorkflowDetailView(APIView):
    serializer_class = WorkflowSerializer
    permission_classes = (IsAuthenticated,)

    def get(self, request, workflow_id):
        require(request, "communication.admin.read")
        return success_response(
            WorkflowSerializer(get_object_or_404(CommunicationWorkflow, pk=workflow_id)).data,
            request=request,
        )

    def patch(self, request, workflow_id):
        require(request, "communication.admin.manage")
        serializer = WorkflowUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        reason = data.pop("reason")
        workflow = CommunicationWorkflowService().update(
            workflow_id=workflow_id,
            actor=request.user,
            data=data,
            reason=reason,
            correlation_id=getattr(request, "correlation_id", "") or "",
        )
        return success_response(WorkflowSerializer(workflow).data, request=request)


class AdminWorkflowStateView(APIView):
    serializer_class = WorkflowActionSerializer
    permission_classes = (IsAuthenticated,)

    def post(self, request, workflow_id, action):
        require(request, "communication.admin.manage")
        if action not in {"enable", "disable"}:
            raise PermissionDenied("Unsupported workflow action.")
        serializer = WorkflowActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        workflow, _ = CommunicationWorkflowService().set_enabled(
            workflow_id=workflow_id,
            actor=request.user,
            enabled=action == "enable",
            reason=serializer.validated_data["reason"],
            correlation_id=getattr(request, "correlation_id", "") or "",
        )
        return success_response(WorkflowSerializer(workflow).data, request=request)


class AdminExecutionListView(APIView):
    serializer_class = ExecutionSerializer
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        require(request, "communication.admin.read")
        rows = WorkflowExecution.objects.select_related(
            "workflow", "source_event", "recipient"
        ).order_by("-created_at")
        if request.query_params.get("status"):
            rows = rows.filter(status=request.query_params["status"])
        page = StandardResultsPagination()
        items = page.paginate_queryset(rows, request, view=self)
        return page.get_paginated_response(ExecutionSerializer(items, many=True).data)


class AdminIntentListView(APIView):
    serializer_class = IntentSerializer
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        require(request, "communication.admin.read")
        rows = CommunicationIntent.objects.select_related(
            "execution__workflow", "recipient"
        ).order_by("-created_at")
        if request.query_params.get("status"):
            rows = rows.filter(integration_status=request.query_params["status"])
        page = StandardResultsPagination()
        items = page.paginate_queryset(rows, request, view=self)
        return page.get_paginated_response(IntentSerializer(items, many=True).data)


class AdminIntentRetryView(APIView):
    serializer_class = WorkflowActionSerializer
    permission_classes = (IsAuthenticated,)

    def post(self, request, intent_id):
        require(request, "communication.admin.retry")
        serializer = WorkflowActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        intent = get_object_or_404(
            CommunicationIntent.objects.select_related("execution__workflow"),
            pk=intent_id,
        )
        CommunicationWorkflowAuditEvent.objects.create(
            workflow=intent.execution.workflow,
            actor=request.user,
            action="intent.retry_requested",
            reason=serializer.validated_data["reason"],
            previous_definition={"integration_status": intent.integration_status},
            new_definition={"integration_status": "pending"},
            correlation_id=getattr(request, "correlation_id", "") or "",
        )
        result = CommunicationIntentService().retry(intent.pk)
        return success_response(IntentSerializer(result).data, request=request)


class AdminExceptionListView(APIView):
    serializer_class = InboxExceptionSerializer
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        require(request, "communication.admin.read")
        rows = WorkflowEventInbox.objects.filter(status__in=("failed", "conflict")).order_by(
            "-received_at"
        )
        page = StandardResultsPagination()
        items = page.paginate_queryset(rows, request, view=self)
        return page.get_paginated_response(InboxExceptionSerializer(items, many=True).data)


class AdminIntegrationStatusView(APIView):
    serializer_class = WorkflowSerializer
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        require(request, "communication.admin.read")
        require(request, "communication.admin.metrics")
        counts = CommunicationIntent.objects.values("integration_status").annotate(
            count=Count("id")
        )
        oldest = CommunicationIntent.objects.filter(
            integration_status__in=("pending", "blocked", "retryable_failure")
        ).aggregate(oldest=Min("created_at"))["oldest"]
        return success_response(
            {
                "module_07_handoff_enabled": bool(
                    getattr(
                        settings,
                        "COMMUNICATION_ORCHESTRATION_MODULE07_HANDOFF_ENABLED",
                        False,
                    )
                ),
                "intent_counts": {
                    item["integration_status"]: item["count"] for item in counts
                },
                "oldest_outstanding_intent": oldest,
                "delivery_status_available": False,
            },
            request=request,
        )
