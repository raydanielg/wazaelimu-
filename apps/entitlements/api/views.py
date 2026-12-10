import hmac

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.common.exceptions import DomainError
from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.entitlements.api.serializers import (
    AccessCheckSerializer,
    AccessDecisionSerializer,
    AdminEntitlementDetailSerializer,
    EntitlementActionSerializer,
    EntitlementEventSerializer,
    EntitlementSerializer,
    IntegrationExceptionSerializer,
    IntegrationResultSerializer,
    InternalAccessDecisionSerializer,
    InternalEventSerializer,
    LibraryEntrySerializer,
)
from apps.entitlements.integrations.audit import EntitlementAuditAdapter
from apps.entitlements.models import (
    Entitlement,
    EntitlementEvent,
    EntitlementIntegrationException,
)
from apps.entitlements.services.access import EntitlementAccessService
from apps.entitlements.services.grants import EntitlementGrantService
from apps.entitlements.services.library import LibraryProjectionService, MyLibraryService
from apps.entitlements.services.lifecycle import (
    EntitlementLifecycleService,
    EntitlementRefundService,
    ResourceRestrictionService,
)
from apps.notifications.adapters.authorization.module_03_adapter import (
    Module03AuthorizationAdapter,
)


def require_permission(request, code):
    if not Module03AuthorizationAdapter().has_permission(request.user, code, request):
        raise PermissionDenied("Permission denied.")


def require_internal_service(request, service):
    setting_name = f"ENTITLEMENTS_{service.upper()}_SERVICE_TOKEN"
    expected = getattr(settings, setting_name, "")
    supplied = request.headers.get("X-Service-Token", "")
    identity = request.headers.get("X-Service-Identity", "")
    if (
        not expected
        or identity != service
        or not hmac.compare_digest(str(supplied), str(expected))
    ):
        raise PermissionDenied("Internal service authentication failed.")


class MyLibraryListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="entitlements_my_library_list", responses=LibraryEntrySerializer(many=True))
    def get(self, request):
        require_permission(request, "library.own.view")
        query = MyLibraryService().list_for_user(request.user, request.query_params)
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(query, request, view=self)
        page = list(page)
        LibraryProjectionService().refresh_page(page)
        return paginator.get_paginated_response(LibraryEntrySerializer(page, many=True).data)


class MyLibraryDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="entitlements_my_library_detail", responses=LibraryEntrySerializer)
    def get(self, request, entry_id):
        require_permission(request, "library.own.view")
        entry = MyLibraryService().get_for_user(request.user, entry_id)
        if entry is None:
            raise DomainError("Library entry was not found.", code="NOT_FOUND", status_code=404)
        LibraryProjectionService().refresh_page([entry])
        return success_response(LibraryEntrySerializer(entry).data, request=request)


class MyEntitlementListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="entitlements_my_grants_list", responses=EntitlementSerializer(many=True))
    def get(self, request):
        require_permission(request, "entitlements.own.read")
        query = Entitlement.objects.filter(owner=request.user).prefetch_related("permissions")
        status_filter = request.query_params.get("status")
        if status_filter in {"active", "suspended", "revoked", "expired", "refunded"}:
            query = query.filter(status=status_filter)
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(query.order_by("-granted_at"), request, view=self)
        return paginator.get_paginated_response(EntitlementSerializer(page, many=True).data)


class MyEntitlementDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="entitlements_my_grant_detail", responses=EntitlementSerializer)
    def get(self, request, entitlement_id):
        require_permission(request, "entitlements.own.read")
        entitlement = get_object_or_404(
            Entitlement.objects.prefetch_related("permissions"),
            pk=entitlement_id,
            owner=request.user,
        )
        return success_response(EntitlementSerializer(entitlement).data, request=request)


class MyEntitlementHistoryView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="entitlements_my_grant_history", responses=EntitlementEventSerializer(many=True))
    def get(self, request, entitlement_id):
        require_permission(request, "entitlements.own.read")
        entitlement = get_object_or_404(
            Entitlement, pk=entitlement_id, owner=request.user
        )
        events = EntitlementEvent.objects.filter(entitlement=entitlement).order_by(
            "-created_at"
        )
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(events, request, view=self)
        return paginator.get_paginated_response(
            EntitlementEventSerializer(page, many=True).data
        )


class AccessCheckView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "entitlements_access_check"

    @extend_schema(
        operation_id="entitlements_access_check",
        request=AccessCheckSerializer,
        responses=AccessDecisionSerializer,
    )
    def post(self, request, resource_id):
        require_permission(request, "entitlements.access.check_own")
        serializer = AccessCheckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = EntitlementAccessService().check_access(
            user=request.user,
            resource_id=resource_id,
            resource_version_id=serializer.validated_data.get("resource_version_id"),
            access_type=serializer.validated_data["access_type"],
        )
        result.pop("user_id", None)
        return success_response(result, request=request)


class InternalPaymentCapturedView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        operation_id="entitlements_internal_payment_capture",
        request=InternalEventSerializer,
        responses={202: IntegrationResultSerializer},
    )
    def post(self, request):
        require_internal_service(request, "payments")
        serializer = InternalEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = EntitlementGrantService().process_payment_event(
            serializer.validated_data["event_id"]
        )
        return success_response(result, status_code=202, request=request)


class InternalRefundCompletedView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        operation_id="entitlements_internal_refund_completed",
        request=InternalEventSerializer,
        responses={202: IntegrationResultSerializer},
    )
    def post(self, request):
        require_internal_service(request, "payments")
        serializer = InternalEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = EntitlementRefundService().process_payment_event(
            serializer.validated_data["event_id"]
        )
        return success_response(result, status_code=202, request=request)


class InternalResourceRestrictedView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        operation_id="entitlements_internal_resource_restriction",
        request=InternalEventSerializer,
        responses={202: IntegrationResultSerializer},
    )
    def post(self, request):
        require_internal_service(request, "resources")
        serializer = InternalEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = ResourceRestrictionService().process_resource_event(
            serializer.validated_data["event_id"]
        )
        return success_response(result, status_code=202, request=request)


class InternalAccessDecisionView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        operation_id="entitlements_internal_access_decision",
        request=InternalAccessDecisionSerializer,
        responses=AccessDecisionSerializer,
    )
    def post(self, request):
        require_internal_service(request, "media")
        serializer = InternalAccessDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = get_object_or_404(
            get_user_model().objects.filter(is_active=True, account_status="active"),
            pk=serializer.validated_data["user_id"],
        )
        params = serializer.validated_data
        result = EntitlementAccessService().check_access(
            user=user,
            resource_id=params["resource_id"],
            resource_version_id=params.get("resource_version_id"),
            access_type=params["access_type"],
            scope_type=params.get("scope_type", "account"),
            scope_reference_id=params.get("scope_reference_id"),
        )
        result.pop("user_id", None)
        return success_response(result, request=request)


class AdminEntitlementListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="entitlements_admin_list", responses=EntitlementSerializer(many=True))
    def get(self, request):
        require_permission(request, "entitlements.admin.read")
        query = Entitlement.objects.select_related("owner").prefetch_related("permissions")
        for key, field in (
            ("owner_id", "owner_id"),
            ("resource_id", "resource_id"),
            ("order_reference", "source_order_reference"),
            ("status", "status"),
        ):
            value = request.query_params.get(key)
            if value:
                query = query.filter(**{field: value})
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(query.order_by("-created_at"), request, view=self)
        return paginator.get_paginated_response(EntitlementSerializer(page, many=True).data)


class AdminEntitlementDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="entitlements_admin_detail", responses=AdminEntitlementDetailSerializer)
    def get(self, request, entitlement_id):
        require_permission(request, "entitlements.admin.read")
        entitlement = get_object_or_404(
            Entitlement.objects.select_related("owner").prefetch_related("permissions", "events"),
            pk=entitlement_id,
        )
        return success_response(
            {
                "entitlement": EntitlementSerializer(entitlement).data,
                "events": EntitlementEventSerializer(
                    entitlement.events.order_by("-created_at"), many=True
                ).data,
            },
            request=request,
        )


class AdminEntitlementActionView(APIView):
    permission_classes = (IsAuthenticated,)
    ACTIONS = {
        "suspend": "entitlements.admin.suspend",
        "restore": "entitlements.admin.restore",
        "revoke": "entitlements.admin.revoke",
    }

    @extend_schema(
        operation_id="entitlements_admin_lifecycle_action",
        request=EntitlementActionSerializer,
        responses=EntitlementSerializer,
    )
    def post(self, request, entitlement_id, action):
        permission = self.ACTIONS.get(action)
        if permission is None:
            raise DomainError("Action is invalid.", code="INVALID_ENTITLEMENT_ACTION")
        require_permission(request, permission)
        serializer = EntitlementActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entitlement = EntitlementLifecycleService().transition(
            entitlement_id=entitlement_id,
            action=action,
            actor=request.user,
            reason_code=serializer.validated_data["reason_code"],
            reason=serializer.validated_data["reason"],
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return success_response(EntitlementSerializer(entitlement).data, request=request)


class AdminEntitlementEventsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="entitlements_admin_events", responses=EntitlementEventSerializer(many=True))
    def get(self, request):
        require_permission(request, "entitlements.admin.read")
        query = EntitlementEvent.objects.select_related("entitlement")
        if entitlement_id := request.query_params.get("entitlement_id"):
            query = query.filter(entitlement_id=entitlement_id)
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(query.order_by("-created_at"), request, view=self)
        return paginator.get_paginated_response(EntitlementEventSerializer(page, many=True).data)


class AdminEntitlementExceptionsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="entitlements_admin_exceptions", responses=IntegrationExceptionSerializer(many=True))
    def get(self, request):
        require_permission(request, "entitlements.admin.read")
        query = EntitlementIntegrationException.objects.filter(status="open")
        if source := request.query_params.get("source_module"):
            query = query.filter(source_module=source)
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(query.order_by("created_at"), request, view=self)
        data = [
            {
                "id": item.pk,
                "source_module": item.source_module,
                "source_event_id": item.source_event_id,
                "exception_type": item.exception_type,
                "safe_details": item.safe_details,
                "created_at": item.created_at,
            }
            for item in page
        ]
        return paginator.get_paginated_response(data)


class AdminExceptionResolveView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="entitlements_admin_resolve_exception",
        request=EntitlementActionSerializer,
        responses=IntegrationExceptionSerializer,
    )
    def post(self, request, exception_id):
        require_permission(request, "entitlements.admin.resolve_exceptions")
        serializer = EntitlementActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            exception = get_object_or_404(
                EntitlementIntegrationException.objects.select_for_update(),
                pk=exception_id,
                status="open",
            )
            exception.status = "resolved"
            exception.resolution_reason = serializer.validated_data["reason"]
            exception.resolved_by_reference = request.user.pk
            exception.resolved_at = timezone.now()
            exception.save(
                update_fields=(
                    "status",
                    "resolution_reason",
                    "resolved_by_reference",
                    "resolved_at",
                    "updated_at",
                )
            )
            EntitlementAuditAdapter().record(
                action="entitlements.exception.resolved",
                object_type="entitlement_exception",
                object_id=exception.pk,
                actor=request.user,
                metadata={
                    "reason_code": serializer.validated_data["reason_code"],
                    "source_module": exception.source_module,
                    "exception_type": exception.exception_type,
                },
            )
        return success_response(
            {
                "id": exception.pk,
                "source_module": exception.source_module,
                "source_event_id": exception.source_event_id,
                "exception_type": exception.exception_type,
                "safe_details": exception.safe_details,
                "created_at": exception.created_at,
            },
            request=request,
        )
