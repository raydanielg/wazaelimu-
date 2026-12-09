from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.services.audit_service import sanitize_metadata
from apps.notifications.adapters.identity.module_02_adapter import Module02IdentityAdapter
from apps.notifications.adapters.preferences.module_04_adapter import (
    Module04NotificationPreferenceAdapter,
)
from apps.notifications.constants import CATEGORY_DEFAULTS, EVENT_CATALOG, LOCALES
from apps.notifications.exceptions import NotificationConflictError, NotificationValidationError
from apps.notifications.models import (
    NotificationAuditEvent,
    NotificationCategory,
    NotificationDeliveryAttempt,
    NotificationEventDefinition,
    NotificationMessage,
    NotificationOutbox,
)
from apps.notifications.services.suppression_service import SuppressionService
from apps.notifications.services.template_service import TemplateService


class NotificationService:
    def __init__(self):
        self.templates = TemplateService()
        self.preferences = Module04NotificationPreferenceAdapter()
        self.identity = Module02IdentityAdapter()
        self.suppressions = SuppressionService()

    def category(self, code):
        c = NotificationCategory.objects.filter(code=code, is_active=True).first()
        if not c:
            d = CATEGORY_DEFAULTS.get(code)
            if not d:
                raise NotificationValidationError("Unknown notification category.")
            c = NotificationCategory.objects.create(
                code=code,
                name=d[0],
                owning_module=d[1],
                classification=d[2],
                is_mandatory=d[3],
                allowed_channels=["in_app", "email", "sms", "push"],
                default_channels=["in_app"],
            )
        return c

    def dispatch(
        self,
        event_code,
        recipient,
        context,
        idempotency_key,
        source_module,
        source_event_id=None,
        locale=None,
        scheduled_at=None,
        allow_unverified_contact=False,
        channel_override=None,
    ):
        row = (
            NotificationEventDefinition.objects.filter(event_code=event_code, is_active=True)
            .select_related("category")
            .first()
        )
        spec = EVENT_CATALOG.get(event_code)
        if row:
            spec = {
                "owner": row.owning_module,
                "category": row.category.code,
                "required": row.required_variables,
                "channels": row.supported_channels,
                "priority": row.priority,
            }
        if not spec:
            raise NotificationValidationError("Unknown notification event.")
        if source_module != spec["owner"]:
            raise NotificationValidationError(
                "Event source module is not authorized for this event."
            )
        missing = [x for x in spec.get("required", []) if x not in (context or {})]
        if missing:
            raise NotificationValidationError(
                "Required event context is missing.", details={"fields": missing}
            )
        if (
            not recipient
            or not recipient.is_active
            or recipient.account_status not in {"active", "pending_verification"}
        ):
            raise NotificationValidationError("Invalid notification recipient.")
        cat = self.category(spec["category"])
        locale = locale or self.preferences.get_language(recipient)
        locale = locale if locale in LOCALES else "en"
        channels = []
        for ch in [channel_override] if channel_override else spec["channels"]:
            if ch not in cat.allowed_channels:
                continue
            if cat.requires_marketing_consent or cat.classification == "marketing":
                continue
            if self.suppressions.is_suppressed(user=recipient, category=cat, channel=ch):
                continue
            if cat.is_mandatory or self.preferences.is_enabled(recipient, cat.code, ch):
                if (
                    ch in {"email", "sms"}
                    and not allow_unverified_contact
                    and not self.identity.destination(recipient, ch)
                ):
                    continue
                if (
                    ch == "push"
                    and not recipient.notification_devices.filter(is_active=True).exists()
                ):
                    continue
                channels.append(ch)
        if "in_app" not in channels and cat.is_mandatory:
            channels.insert(0, "in_app")
        if not channels:
            return {"suppressed": True, "reason": "no_eligible_channel"}
        ctx = sanitize_metadata(context or {})
        try:
            with transaction.atomic():
                msg = NotificationMessage.objects.create(
                    event_code=event_code,
                    category=cat,
                    source_module=source_module,
                    source_event_id=source_event_id or "",
                    idempotency_key=idempotency_key,
                    recipient_user=recipient,
                    locale=locale,
                    priority=spec.get("priority", "normal"),
                    safe_context=ctx,
                    scheduled_at=scheduled_at,
                    status="queued" if not scheduled_at else "accepted",
                    expires_at=(scheduled_at or timezone.now()) + timezone.timedelta(hours=72),
                )
                for ch in channels:
                    template, version = self.templates.resolve(event_code, cat, locale, ch)
                    rendered = (
                        self.templates.render(version, ctx)
                        if version
                        else {"title": event_code, "text": str(ctx), "html": ""}
                    )
                    if ch == "in_app":
                        msg.title_snapshot = rendered["title"][:240]
                        msg.in_app_body_snapshot = rendered["text"]
                        msg.template = template
                        msg.template_version = version
                        msg.save()
                    att = NotificationDeliveryAttempt.objects.create(
                        notification_message=msg,
                        channel=ch,
                        provider="in_app" if ch == "in_app" else "console",
                        status="queued",
                        provider_response_metadata_redacted={},
                    )
                    NotificationOutbox.objects.create(
                        message=msg,
                        delivery_attempt=att,
                        event_code=event_code,
                        source_module=source_module,
                        source_event_id=source_event_id or "",
                        idempotency_key=idempotency_key,
                        next_attempt_at=scheduled_at or timezone.now(),
                        safe_metadata={"channel": ch},
                    )
                NotificationAuditEvent.objects.create(
                    actor=None,
                    subject_user=recipient,
                    message=msg,
                    action="notification.accepted",
                    safe_metadata={"event_code": event_code, "channels": channels},
                )
            transaction.on_commit(
                lambda: __import__(
                    "apps.notifications.tasks.dispatch_tasks", fromlist=["process_outbox"]
                ).process_outbox.delay()
            )
            return msg
        except IntegrityError as e:
            existing = NotificationMessage.objects.filter(
                source_module=source_module,
                event_code=event_code,
                idempotency_key=idempotency_key,
                recipient_user=recipient,
            ).first()
            if existing:
                return existing
            raise NotificationConflictError("Duplicate notification event.") from e

    def bulk_dispatch(self, event_code, recipients, context, idempotency_key, source_module):
        return [
            self.dispatch(event_code, u, context, f"{idempotency_key}:{u.id}", source_module)
            for u in recipients
        ]
