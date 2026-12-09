import hmac

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.notifications.adapters.authorization.module_03_adapter import Module03AuthorizationAdapter
from apps.notifications.exceptions import (
    NotificationPermissionDenied,
    NotificationValidationError,
)
from apps.notifications.models import (
    NotificationCategory,
    NotificationDeliveryAttempt,
    NotificationDevice,
    NotificationMessage,
    NotificationOutbox,
    NotificationSchedule,
    NotificationSuppression,
    NotificationTemplate,
    NotificationTemplateVersion,
)
from apps.notifications.services.analytics_service import AnalyticsService
from apps.notifications.services.audit_service import NotificationAuditService
from apps.notifications.services.device_service import DeviceService
from apps.notifications.services.notification_service import NotificationService
from apps.notifications.services.provider_callback_service import ProviderCallbackService
from apps.notifications.services.retry_service import RetryService
from apps.notifications.services.template_service import TemplateService


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationMessage
        fields = (
            "id",
            "notification_reference",
            "event_code",
            "locale",
            "priority",
            "title_snapshot",
            "in_app_body_snapshot",
            "action_type",
            "action_reference",
            "status",
            "read_at",
            "dismissed_at",
            "created_at",
            "expires_at",
        )


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationCategory
        fields = (
            "code",
            "name",
            "description",
            "owning_module",
            "classification",
            "priority",
            "allowed_channels",
            "default_channels",
            "is_mandatory",
            "requires_marketing_consent",
            "is_active",
        )


class DeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationDevice
        fields = (
            "id",
            "installation_id",
            "platform",
            "provider",
            "app_version",
            "device_model",
            "locale",
            "is_active",
            "registered_at",
            "last_seen_at",
            "revoked_at",
        )
        read_only_fields = ("is_active", "registered_at", "last_seen_at", "revoked_at")


class Base(APIView):
    permission_classes = (IsAuthenticated,)


def own_message(user, pk):
    m = get_object_or_404(NotificationMessage, pk=pk, recipient_user=user)
    if m.recipient_user_id != user.id:
        raise NotificationPermissionDenied()
    return m


class InboxView(Base):
    serializer_class = MessageSerializer

    def get(self, req):
        require_user(req, "notifications.inbox.view_own")
        qs = req.user.notification_messages.filter(dismissed_at__isnull=True).order_by(
            "-created_at"
        )
        if req.query_params.get("unread") == "true":
            qs = qs.filter(read_at__isnull=True)
        p = StandardResultsPagination()
        return p.get_paginated_response(
            MessageSerializer(p.paginate_queryset(qs, req), many=True).data
        )


class InboxDetailView(Base):
    serializer_class = MessageSerializer

    def get(self, req, pk):
        require_user(req, "notifications.inbox.view_own")
        return success_response(MessageSerializer(own_message(req.user, pk)).data, request=req)

    def post(self, req, pk, action=None):
        require_user(req, "notifications.inbox.manage_own")
        m = own_message(req.user, pk)
        if action == "read":
            m.read_at = timezone.now()
        elif action == "unread":
            m.read_at = None
        elif action == "dismiss":
            m.dismissed_at = timezone.now()
        else:
            raise NotificationValidationError("Unsupported inbox action.")
        m.save()
        return success_response(
            {"notification_id": m.id, "read_at": m.read_at},
            message="Notification updated.",
            request=req,
        )


class UnreadCountView(Base):
    serializer_class = MessageSerializer

    def get(self, req):
        require_user(req, "notifications.inbox.view_own")
        return success_response(
            {
                "unread_count": req.user.notification_messages.filter(
                    read_at__isnull=True, dismissed_at__isnull=True
                ).count()
            },
            request=req,
        )


class ReadAllView(Base):
    serializer_class = MessageSerializer

    def post(self, req):
        require_user(req, "notifications.inbox.manage_own")
        n = req.user.notification_messages.filter(read_at__isnull=True).update(
            read_at=timezone.now()
        )
        return success_response(
            {"updated": n}, message="Notifications marked as read.", request=req
        )


class HistoryView(InboxView):
    pass


class CategoriesView(Base):
    serializer_class = CategorySerializer

    def get(self, req):
        require_user(req, "notifications.categories.view")
        return success_response(
            CategorySerializer(NotificationCategory.objects.filter(is_active=True), many=True).data,
            request=req,
        )


class CategoryDetailView(Base):
    serializer_class = CategorySerializer

    def get(self, req, code):
        require_user(req, "notifications.categories.view")
        return success_response(
            CategorySerializer(get_object_or_404(NotificationCategory, code=code)).data, request=req
        )


class DevicesView(Base):
    serializer_class = DeviceSerializer

    def get(self, req):
        require_user(req, "notifications.devices.view_own")
        return success_response(
            DeviceSerializer(req.user.notification_devices.filter(is_active=True), many=True).data,
            request=req,
        )

    def post(self, req):
        require_user(req, "notifications.devices.manage_own")
        d = DeviceService().register(req.user, req.data)
        return success_response(
            DeviceSerializer(d).data, status_code=201, message="Device registered.", request=req
        )


class DeviceDetailView(Base):
    serializer_class = DeviceSerializer

    def patch(self, req, pk):
        require_user(req, "notifications.devices.manage_own")
        d = get_object_or_404(NotificationDevice, pk=pk, user=req.user, is_active=True)
        for f in ("app_version", "device_model", "locale"):
            setattr(d, f, req.data.get(f, getattr(d, f)))
        d.save()
        return success_response(DeviceSerializer(d).data, request=req)

    def delete(self, req, pk):
        require_user(req, "notifications.devices.manage_own")
        DeviceService().revoke(req.user, get_object_or_404(NotificationDevice, pk=pk))
        return success_response({}, status_code=204, request=req)


class DeviceRefreshView(Base):
    serializer_class = DeviceSerializer

    def post(self, req, pk):
        require_user(req, "notifications.devices.manage_own")
        d = get_object_or_404(NotificationDevice, pk=pk, user=req.user, is_active=True)
        d.set_token(req.data.get("device_token", ""))
        d.last_seen_at = timezone.now()
        d.save()
        return success_response(
            DeviceSerializer(d).data, message="Device token refreshed.", request=req
        )


class RevokeAllDevicesView(Base):
    serializer_class = DeviceSerializer

    def post(self, req):
        require_user(req, "notifications.devices.manage_own")
        DeviceService().revoke(req.user, None, True)
        return success_response({}, message="Devices revoked.", request=req)


def require_user(req, permission):
    if not Module03AuthorizationAdapter().has_permission(req.user, permission, req):
        raise NotificationPermissionDenied()


def require_admin(req, permission):
    if not Module03AuthorizationAdapter().has_permission(req.user, permission, req):
        raise NotificationPermissionDenied()


def internal_authorized(req):
    secret = getattr(settings, "NOTIFICATION_INTERNAL_SERVICE_TOKEN", "")
    return bool(secret) and hmac.compare_digest(secret, req.headers.get("X-Service-Token", ""))


class IdentityDeliveryView(APIView):
    serializer_class = MessageSerializer
    permission_classes = (AllowAny,)

    def post(self, req):
        if not internal_authorized(req):
            raise NotificationPermissionDenied("Service authentication failed.")
        from apps.identity.models import User
        from apps.notifications.services.identity_delivery_service import IdentityDeliveryService

        u = get_object_or_404(User, id=req.data.get("recipient_user_id"))
        msg = IdentityDeliveryService().deliver(
            u,
            req.data.get("purpose"),
            req.data.get("channel"),
            req.data.get("protected_payload", ""),
            timezone.now() + timezone.timedelta(minutes=10),
        )
        return success_response(
            {"notification_reference": msg.notification_reference}, status_code=201, request=req
        )


class ProviderWebhookView(APIView):
    serializer_class = MessageSerializer
    permission_classes = (AllowAny,)

    def post(self, req, provider):
        body = req.body if isinstance(req.body, bytes) else bytes(req.body)
        ProviderCallbackService().verify(
            provider,
            body,
            req.headers.get("X-Notification-Signature", ""),
            timestamp=req.headers.get("X-Notification-Timestamp"),
        )
        result = ProviderCallbackService().process(provider, req.data)
        return success_response(result, request=req)


class AdminAnalyticsView(Base):
    serializer_class = MessageSerializer

    def get(self, req):
        require_admin(req, "notifications.admin.analytics.view")
        return success_response(AnalyticsService().dashboard(), request=req)


class AdminMessagesView(Base):
    serializer_class = MessageSerializer

    def get(self, req):
        require_admin(req, "notifications.admin.messages.view")
        qs = NotificationMessage.objects.select_related("recipient_user", "category").order_by(
            "-created_at"
        )
        p = StandardResultsPagination()
        return p.get_paginated_response(
            MessageSerializer(p.paginate_queryset(qs, req), many=True).data
        )


class AdminDeliveriesView(Base):
    serializer_class = MessageSerializer

    def get(self, req):
        require_admin(req, "notifications.admin.deliveries.view")
        qs = NotificationDeliveryAttempt.objects.select_related("notification_message").order_by(
            "-created_at"
        )
        data = [
            {
                "id": x.id,
                "channel": x.channel,
                "provider": x.provider,
                "status": x.status,
                "attempt_number": x.attempt_number,
                "error_code": x.error_code,
                "message": str(x.notification_message_id),
            }
            for x in qs[:100]
        ]
        return success_response(data, request=req)


class AdminDeliveryRetryView(Base):
    serializer_class = MessageSerializer

    def post(self, req, pk):
        require_admin(req, "notifications.admin.deliveries.retry")
        attempt = get_object_or_404(NotificationDeliveryAttempt, pk=pk)
        RetryService().retry(attempt)
        NotificationAuditService().record(
            actor=req.user,
            action="delivery.manual_retry",
            subject_user=attempt.notification_message.recipient_user,
            message=attempt.notification_message,
            metadata={"delivery_id": str(attempt.id), "channel": attempt.channel},
        )
        return success_response({"id": attempt.id}, message="Delivery retry queued.", request=req)


class AdminMessageCancelView(Base):
    serializer_class = MessageSerializer

    def post(self, req, pk):
        require_admin(req, "notifications.admin.operations.manage")
        m = get_object_or_404(NotificationMessage, pk=pk)
        m.status = "cancelled"
        m.save()
        NotificationOutbox.objects.filter(
            message=m, status__in=("pending", "retry_scheduled")
        ).update(status="cancelled")
        NotificationAuditService().record(
            actor=req.user,
            action="message.cancelled",
            subject_user=m.recipient_user,
            message=m,
            metadata={"event_code": m.event_code},
        )
        return success_response(
            {"id": m.id, "status": m.status}, message="Notification cancelled.", request=req
        )


class TemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationTemplate
        fields = (
            "id",
            "code",
            "name",
            "description",
            "owning_module",
            "classification",
            "status",
            "current_version",
            "created_at",
            "updated_at",
        )


class TemplateVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationTemplateVersion
        fields = (
            "id",
            "template",
            "version_number",
            "locale",
            "channel",
            "subject_template",
            "title_template",
            "body_text_template",
            "body_html_template",
            "variable_schema",
            "content_hash",
            "status",
            "published_at",
            "created_at",
        )


class AdminTemplatesView(Base):
    serializer_class = TemplateSerializer

    def get(self, req):
        require_admin(req, "notifications.admin.templates.view")
        return success_response(
            TemplateSerializer(NotificationTemplate.objects.all().order_by("code"), many=True).data,
            request=req,
        )

    def post(self, req):
        require_admin(req, "notifications.admin.templates.create")
        cat = get_object_or_404(NotificationCategory, code=req.data.get("category"))
        t = NotificationTemplate.objects.create(
            code=req.data.get("code"),
            category=cat,
            name=req.data.get("name") or req.data.get("code"),
            description=req.data.get("description", ""),
            owning_module=req.data.get("owning_module", "core"),
            classification=cat.classification,
            created_by=req.user,
            updated_by=req.user,
        )
        return success_response(TemplateSerializer(t).data, status_code=201, request=req)


class AdminTemplateDetailView(Base):
    serializer_class = TemplateSerializer

    def patch(self, req, pk):
        require_admin(req, "notifications.admin.templates.update")
        t = get_object_or_404(NotificationTemplate, pk=pk)
        if t.status == "published":
            raise NotificationValidationError(
                "Published templates are immutable; create a new version."
            )
        for f in ("name", "description", "status"):
            setattr(t, f, req.data.get(f, getattr(t, f)))
        t.updated_by = req.user
        t.save()
        return success_response(TemplateSerializer(t).data, request=req)


class AdminTemplateVersionsView(Base):
    serializer_class = TemplateVersionSerializer

    def post(self, req, pk):
        require_admin(req, "notifications.admin.templates.update")
        t = get_object_or_404(NotificationTemplate, pk=pk)
        v = TemplateService().create_version(t, req.data, req.user)
        return success_response(TemplateVersionSerializer(v).data, status_code=201, request=req)


class AdminTemplatePublishView(Base):
    serializer_class = TemplateVersionSerializer

    def post(self, req, pk):
        require_admin(req, "notifications.admin.templates.publish")
        v = get_object_or_404(
            NotificationTemplateVersion, pk=req.data.get("version_id"), template_id=pk
        )
        published = TemplateService().publish(v, req.user)
        NotificationAuditService().record(
            actor=req.user,
            action="template.published",
            metadata={"template": v.template.code, "version": v.version_number},
        )
        return success_response(
            TemplateVersionSerializer(published).data,
            message="Template published.",
            request=req,
        )


class AdminTemplatePreviewView(Base):
    serializer_class = TemplateVersionSerializer

    def post(self, req, pk):
        require_admin(req, "notifications.admin.templates.view")
        v = get_object_or_404(
            NotificationTemplateVersion, pk=req.data.get("version_id"), template_id=pk
        )
        return success_response(
            TemplateService().render(v, req.data.get("context") or {}), request=req
        )


class AdminTemplateHistoryView(Base):
    serializer_class = TemplateVersionSerializer

    def get(self, req, pk):
        require_admin(req, "notifications.admin.templates.view")
        return success_response(
            TemplateVersionSerializer(
                NotificationTemplateVersion.objects.filter(template_id=pk), many=True
            ).data,
            request=req,
        )


class AdminProvidersView(Base):
    serializer_class = MessageSerializer

    def get(self, req):
        require_admin(req, "notifications.admin.providers.view")
        from apps.notifications.services.provider_service import provider_capabilities

        return success_response(provider_capabilities(), request=req)


class AdminCategoriesView(Base):
    serializer_class = CategorySerializer

    def get(self, req):
        require_admin(req, "notifications.admin.operations.manage")
        return success_response(
            CategorySerializer(NotificationCategory.objects.order_by("code"), many=True).data,
            request=req,
        )

    def post(self, req):
        require_admin(req, "notifications.admin.operations.manage")
        data = req.data
        cat = NotificationCategory.objects.create(
            code=data.get("code"),
            name=data.get("name") or data.get("code"),
            description=data.get("description", ""),
            owning_module=data.get("owning_module", "core"),
            classification=data.get("classification", "transactional"),
            is_mandatory=bool(data.get("is_mandatory", False)),
            allowed_channels=data.get("allowed_channels") or ["in_app"],
            default_channels=data.get("default_channels") or ["in_app"],
            requires_marketing_consent=data.get("classification") == "marketing",
            created_by=req.user,
            updated_by=req.user,
        )
        return success_response(CategorySerializer(cat).data, status_code=201, request=req)


class AdminSchedulesView(Base):
    serializer_class = MessageSerializer

    def get(self, req):
        require_admin(req, "notifications.admin.operations.manage")
        rows = NotificationSchedule.objects.order_by("-scheduled_at")[:100]
        data = [
            {
                "id": x.id,
                "event_code": x.event_definition.get("event_code"),
                "scheduled_at": x.scheduled_at,
                "status": x.status,
                "executed_at": x.executed_at,
                "cancelled_at": x.cancelled_at,
            }
            for x in rows
        ]
        return success_response(data, request=req)

    def post(self, req):
        require_admin(req, "notifications.admin.operations.manage")
        from apps.notifications.services.scheduling_service import SchedulingService

        scheduled_at = req.data.get("scheduled_at")
        if not scheduled_at:
            raise NotificationValidationError("scheduled_at is required.")
        row = SchedulingService().create(
            req.user,
            {
                "event_code": req.data.get("event_code"),
                "recipient_user_id": req.data.get("recipient_user_id"),
                "context": req.data.get("context") or {},
                "idempotency_key": req.data.get("idempotency_key"),
                "source_module": req.data.get("source_module", "core"),
                "source_event_id": req.data.get("source_event_id"),
            },
            scheduled_at,
        )
        return success_response({"id": row.id, "status": row.status}, status_code=201, request=req)


class AdminScheduleCancelView(Base):
    serializer_class = MessageSerializer

    def post(self, req, pk):
        require_admin(req, "notifications.admin.operations.manage")
        from apps.notifications.services.scheduling_service import SchedulingService

        row = SchedulingService().cancel(get_object_or_404(NotificationSchedule, pk=pk))
        return success_response({"id": row.id, "status": row.status}, request=req)


class AdminSuppressionsView(Base):
    serializer_class = MessageSerializer

    def get(self, req):
        require_admin(req, "notifications.admin.operations.manage")
        rows = NotificationSuppression.objects.order_by("-created_at")[:100]
        return success_response(
            [
                {
                    "id": x.id,
                    "user": str(x.user_id) if x.user_id else None,
                    "category": x.category.code if x.category_id else None,
                    "channel": x.channel,
                    "reason_code": x.reason_code,
                    "active": x.active,
                    "expires_at": x.expires_at,
                }
                for x in rows
            ],
            request=req,
        )

    def post(self, req):
        require_admin(req, "notifications.admin.operations.manage")
        from apps.identity.models import User
        from apps.notifications.services.suppression_service import SuppressionService

        user = User.objects.filter(id=req.data.get("user_id")).first()
        cat = NotificationCategory.objects.filter(code=req.data.get("category")).first()
        row = SuppressionService().create(
            user=user,
            category=cat,
            channel=req.data.get("channel", ""),
            reason_code=req.data.get("reason_code", "manual_suppression"),
            expires_at=req.data.get("expires_at"),
        )
        return success_response({"id": row.id, "active": row.active}, status_code=201, request=req)


class AdminSuppressionLiftView(Base):
    serializer_class = MessageSerializer

    def post(self, req, pk):
        require_admin(req, "notifications.admin.operations.manage")
        from apps.notifications.services.suppression_service import SuppressionService

        row = SuppressionService().lift(get_object_or_404(NotificationSuppression, pk=pk))
        return success_response({"id": row.id, "active": row.active}, request=req)


class InternalEventsView(APIView):
    serializer_class = MessageSerializer
    permission_classes = (AllowAny,)

    def post(self, req):
        if not internal_authorized(req):
            raise NotificationPermissionDenied("Service authentication failed.")
        from apps.identity.models import User

        u = get_object_or_404(User, id=req.data.get("recipient_user_id"))
        msg = NotificationService().dispatch(
            req.data.get("event_code"),
            u,
            req.data.get("context") or {},
            req.data.get("idempotency_key"),
            req.data.get("source_module"),
            req.data.get("source_event_id"),
        )
        return success_response(
            {
                "notification_reference": getattr(msg, "notification_reference", None),
                "suppressed": isinstance(msg, dict),
            },
            status_code=201,
            request=req,
        )


class AdminDashboardView(Base):
    serializer_class = MessageSerializer

    def get(self, req):
        if not Module03AuthorizationAdapter().has_permission(
            req.user, "notifications.admin.dashboard.view", req
        ):
            raise NotificationPermissionDenied()
        data = {
            "messages": NotificationMessage.objects.count(),
            "queued": NotificationMessage.objects.filter(status="queued").count(),
            "deliveries": NotificationDeliveryAttempt.objects.count(),
            "failed": NotificationDeliveryAttempt.objects.filter(status="failed").count(),
            "dead_letters": NotificationDeliveryAttempt.objects.filter(
                status="dead_letter"
            ).count(),
        }
        return success_response(data, request=req)
