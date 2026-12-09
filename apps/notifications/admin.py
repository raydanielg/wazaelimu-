from django.contrib import admin

from .models import (
    NotificationAuditEvent,
    NotificationCategory,
    NotificationDeliveryAttempt,
    NotificationDevice,
    NotificationMessage,
    NotificationOutbox,
    NotificationProviderEvent,
    NotificationSchedule,
    NotificationSuppression,
    NotificationTemplate,
    NotificationTemplateVersion,
)

for m in (
    NotificationCategory,
    NotificationTemplate,
    NotificationTemplateVersion,
    NotificationMessage,
    NotificationDeliveryAttempt,
    NotificationOutbox,
    NotificationDevice,
    NotificationProviderEvent,
    NotificationSchedule,
    NotificationSuppression,
    NotificationAuditEvent,
):

    @admin.register(m)
    class N(admin.ModelAdmin):
        list_display = tuple(f.name for f in m._meta.fields[:4])
        readonly_fields = (
            ("created_at", "updated_at") if hasattr(m, "updated_at") else ("created_at",)
        )

        def has_change_permission(self, request, obj=None):
            return bool(request.user and request.user.is_staff)
