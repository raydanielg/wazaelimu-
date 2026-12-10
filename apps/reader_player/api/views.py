from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.common.exceptions import DomainError
from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.notifications.adapters.authorization.module_03_adapter import (
    Module03AuthorizationAdapter,
)
from apps.reader_player.api.serializers import (
    AdminSessionRevokeSerializer,
    ContinueLearningSerializer,
    DeliveryResponseSerializer,
    DownloadAuthorizationSerializer,
    LearningProgressSerializer,
    PlayerConfigurationSerializer,
    PlayerHeartbeatSerializer,
    PlayerSessionSerializer,
    ReaderConfigurationSerializer,
    ReaderProgressUpdateSerializer,
    ReaderSessionSerializer,
    ReaderSessionStartResponseSerializer,
    ResourceVersionQuerySerializer,
    SessionStartSerializer,
)
from apps.reader_player.integrations.audit import ConsumptionAudit
from apps.reader_player.models import LearningProgress, PlayerSession, ReaderSession
from apps.reader_player.services.download import DownloadAuthorizationService
from apps.reader_player.services.player import PlayerSessionService
from apps.reader_player.services.progress import ContinueLearningService
from apps.reader_player.services.reader import ReaderSessionService


def require_permission(request, code):
    if not Module03AuthorizationAdapter().has_permission(request.user, code, request):
        raise PermissionDenied("Permission denied.")


class ReaderConfigurationView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="reader_configuration",
        responses=ReaderConfigurationSerializer,
    )
    def get(self, request, resource_id):
        require_permission(request, "reader.sessions.own.manage")
        serializer = ResourceVersionQuerySerializer(
            data={"resource_version_id": request.query_params.get("resource_version_id")}
        )
        serializer.is_valid(raise_exception=True)
        result = ReaderSessionService().configuration(
            user=request.user,
            resource_id=resource_id,
            resource_version_id=serializer.validated_data["resource_version_id"],
        )
        return success_response(result, request=request)


class ReaderSessionCreateView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "reader_session_create"

    @extend_schema(
        operation_id="reader_session_create",
        request=SessionStartSerializer,
        responses={201: ReaderSessionStartResponseSerializer},
    )
    def post(self, request, resource_id):
        require_permission(request, "reader.sessions.own.manage")
        serializer = SessionStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session, progress, page_count, delivery = ReaderSessionService().start(
            user=request.user,
            resource_id=resource_id,
            resource_version_id=serializer.validated_data["resource_version_id"],
            client_platform=serializer.validated_data["client_platform"],
            device_reference=serializer.validated_data.get("device_reference", ""),
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return success_response(
            {
                "session": ReaderSessionSerializer(session).data,
                "progress": LearningProgressSerializer(progress).data,
                "page_count": page_count,
                "delivery": delivery,
            },
            status_code=201,
            request=request,
        )


class ReaderSessionDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="reader_session_detail",
        responses=ReaderSessionStartResponseSerializer,
    )
    def get(self, request, session_id):
        require_permission(request, "reader.sessions.own.manage")
        session, progress, delivery = ReaderSessionService().get_for_user(
            user=request.user, session_id=session_id, refresh_delivery=True
        )
        return success_response(
            {
                "session": ReaderSessionSerializer(session).data,
                "progress": LearningProgressSerializer(progress).data if progress else None,
                "delivery": delivery,
            },
            request=request,
        )


class ReaderProgressView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "reader_progress_update"

    @extend_schema(
        operation_id="reader_progress_update",
        request=ReaderProgressUpdateSerializer,
        responses=LearningProgressSerializer,
    )
    def patch(self, request, session_id):
        require_permission(request, "learning.progress.own.update")
        serializer = ReaderProgressUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        progress = ReaderSessionService().record_progress(
            user=request.user,
            session_id=session_id,
            **serializer.validated_data,
        )
        return success_response(LearningProgressSerializer(progress).data, request=request)


class ReaderSessionActionView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="reader_session_action",
        request=None,
        responses=ReaderSessionStartResponseSerializer,
    )
    def post(self, request, session_id, action):
        require_permission(request, "reader.sessions.own.manage")
        service = ReaderSessionService()
        if action == "resume":
            session, progress, delivery = service.resume(user=request.user, session_id=session_id)
            return success_response(
                {
                    "session": ReaderSessionSerializer(session).data,
                    "progress": LearningProgressSerializer(progress).data if progress else None,
                    "delivery": delivery,
                },
                request=request,
            )
        if action == "pause":
            session = service.pause(user=request.user, session_id=session_id)
        elif action == "close":
            session = service.close(user=request.user, session_id=session_id)
        else:
            raise DomainError("Reader action is invalid.", code="INVALID_READER_ACTION")
        return success_response(ReaderSessionSerializer(session).data, request=request)


class PlayerConfigurationView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="player_configuration",
        responses=PlayerConfigurationSerializer,
    )
    def get(self, request, resource_id):
        require_permission(request, "player.sessions.own.manage")
        serializer = ResourceVersionQuerySerializer(
            data={"resource_version_id": request.query_params.get("resource_version_id")}
        )
        serializer.is_valid(raise_exception=True)
        return success_response(
            PlayerSessionService().configuration(
                user=request.user,
                resource_id=resource_id,
                resource_version_id=serializer.validated_data["resource_version_id"],
            ),
            request=request,
        )


class PlayerSessionCreateView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "player_session_create"

    @extend_schema(
        operation_id="player_session_create",
        request=SessionStartSerializer,
        responses={503: PlayerSessionSerializer},
    )
    def post(self, request, resource_id):
        require_permission(request, "player.sessions.own.manage")
        serializer = SessionStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        PlayerSessionService().start(
            user=request.user,
            resource_id=resource_id,
            resource_version_id=serializer.validated_data["resource_version_id"],
            client_platform=serializer.validated_data["client_platform"],
            device_reference=serializer.validated_data.get("device_reference", ""),
            correlation_id=getattr(request, "correlation_id", ""),
        )
        raise DomainError(
            "Video playback provider is unavailable.",
            code="VIDEO_PLAYBACK_PROVIDER_UNAVAILABLE",
            status_code=503,
        )


class PlayerSessionDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(operation_id="player_session_detail", responses=PlayerSessionSerializer)
    def get(self, request, session_id):
        require_permission(request, "player.sessions.own.manage")
        session = PlayerSessionService().get_for_user(
            user=request.user, session_id=session_id
        )
        return success_response(PlayerSessionSerializer(session).data, request=request)


class PlayerHeartbeatView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "player_heartbeat"

    @extend_schema(
        operation_id="player_heartbeat",
        request=PlayerHeartbeatSerializer,
        responses={503: PlayerSessionSerializer},
    )
    def post(self, request, session_id):
        require_permission(request, "player.sessions.own.manage")
        serializer = PlayerHeartbeatSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        PlayerSessionService().heartbeat(
            user=request.user, session_id=session_id, **serializer.validated_data
        )
        raise DomainError(
            "Video playback provider is unavailable.",
            code="VIDEO_PLAYBACK_PROVIDER_UNAVAILABLE",
            status_code=503,
        )


class PlayerSessionCloseView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="player_session_close",
        request=None,
        responses=PlayerSessionSerializer,
    )
    def post(self, request, session_id):
        require_permission(request, "player.sessions.own.manage")
        session = PlayerSessionService().close(user=request.user, session_id=session_id)
        return success_response(PlayerSessionSerializer(session).data, request=request)


class LearningProgressListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="learning_progress_list",
        responses=LearningProgressSerializer(many=True),
    )
    def get(self, request):
        require_permission(request, "learning.download.own.create")
        query = LearningProgress.objects.filter(user=request.user).order_by(
            "-last_activity_at", "id"
        )
        content_type = request.query_params.get("content_type")
        if content_type in {"ebook", "video"}:
            query = query.filter(content_type=content_type)
        if request.path.endswith("/completed/"):
            query = query.filter(completed_at__isnull=False)
        elif request.query_params.get("completed") == "false":
            query = query.filter(completed_at__isnull=True)
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(query, request, view=self)
        return paginator.get_paginated_response(
            LearningProgressSerializer(page, many=True).data
        )


class ContinueLearningView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="learning_continue_list",
        responses=ContinueLearningSerializer(many=True),
    )
    def get(self, request):
        require_permission(request, "learning.progress.own.read")
        query = ContinueLearningService().list_for_user(
            user=request.user,
            filters={"content_type": request.query_params.get("content_type")},
        )
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(query, request, view=self)
        service = ContinueLearningService()
        result = [service.summarize(user=request.user, progress=item) for item in page]
        return paginator.get_paginated_response(
            ContinueLearningSerializer(result, many=True).data
        )


class LearningProgressDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="learning_progress_detail",
        responses=ContinueLearningSerializer,
    )
    def get(self, request, resource_id):
        require_permission(request, "learning.progress.own.read")
        progress = ContinueLearningService().get_for_user(
            user=request.user, resource_id=resource_id
        )
        return success_response(
            ContinueLearningSerializer(
                ContinueLearningService().summarize(user=request.user, progress=progress)
            ).data,
            request=request,
        )


class DownloadAuthorizationView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="resource_download_authorization",
        request=DownloadAuthorizationSerializer,
        responses={201: DeliveryResponseSerializer},
    )
    def post(self, request, resource_id):
        require_permission(request, "learning.download.own.create")
        serializer = DownloadAuthorizationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        delivery = DownloadAuthorizationService().authorize(
            user=request.user,
            resource_id=resource_id,
            resource_version_id=serializer.validated_data["resource_version_id"],
            correlation_id=getattr(request, "correlation_id", ""),
        )
        return success_response(delivery, status_code=201, request=request)


class AdminConsumptionSessionListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="admin_consumption_sessions",
        responses=ReaderSessionSerializer(many=True),
    )
    def get(self, request):
        require_permission(request, "reader_player.admin.read")
        reader_sessions = ReaderSession.objects.select_related("user").order_by(
            "-created_at"
        )
        player_sessions = PlayerSession.objects.select_related("user").order_by(
            "-created_at"
        )
        return success_response(
            {
                "reader_sessions": ReaderSessionSerializer(
                    reader_sessions[:100], many=True
                ).data,
                "player_sessions": PlayerSessionSerializer(
                    player_sessions[:100], many=True
                ).data,
            },
            request=request,
        )


class AdminSessionRevokeView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        operation_id="admin_revoke_consumption_session",
        request=AdminSessionRevokeSerializer,
        responses=PlayerSessionSerializer,
    )
    def post(self, request, session_type, session_id):
        require_permission(request, "reader_player.admin.revoke")
        serializer = AdminSessionRevokeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data["reason"].strip()
        if not reason:
            raise DomainError("A revocation reason is required.", code="REASON_REQUIRED")
        if session_type not in {"reader", "player"}:
            raise DomainError("Session type is invalid.", code="INVALID_SESSION_TYPE")
        model = ReaderSession if session_type == "reader" else PlayerSession
        with transaction.atomic():
            session = get_object_or_404(model.objects.select_for_update(), pk=session_id)
            session.session_status = "revoked"
            if session_type == "player":
                session.ended_at = timezone.now()
                session.termination_reason = reason[:100]
                session.save(
                    update_fields=(
                        "session_status",
                        "ended_at",
                        "termination_reason",
                        "updated_at",
                    )
                )
            else:
                session.closed_at = timezone.now()
                session.failure_code = "ADMIN_REVOKED"
                session.save(
                    update_fields=(
                        "session_status",
                        "closed_at",
                        "failure_code",
                        "updated_at",
                    )
                )
            ConsumptionAudit().record(
                action="reader_player.session.admin_revoked",
                user=request.user,
                object_type=f"{session_type}_session",
                object_id=session.pk,
                metadata={"reason": reason[:300]},
            )
        return success_response({"session_id": str(session.pk), "status": "revoked"}, request=request)
