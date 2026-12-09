from apps.users.models import NotificationPreference, UserPreference

PREFERENCE_CODE_MAP = {
    "account.security": "security.alert",
    "account.verification": "security.alert",
    "creator.application": "creator.activity",
    "publisher.membership": "creator.activity",
    "organization.application": "account.activity",
    "organization.membership": "account.activity",
    "institution.application": "account.activity",
    "institution.membership": "account.activity",
    "payment.success": "purchase.update",
    "payment.pending": "purchase.update",
    "payment.failed": "purchase.update",
    "payment.refund": "purchase.update",
    "order.created": "order.update",
    "order.confirmed": "order.update",
    "order.cancelled": "order.update",
    "order.completed": "order.update",
    "platform.announcement": "product.update",
    "learning.reminder": "learning.reminder",
    "marketing.communication": "marketing.communication",
}


class Module04NotificationPreferenceAdapter:
    def get_language(self, user):
        p = UserPreference.objects.filter(user=user).first()
        return getattr(p, "preferred_language", "en") or "en"

    def is_enabled(self, user, category_code, channel):
        preference_code = PREFERENCE_CODE_MAP.get(category_code, category_code)
        row = NotificationPreference.objects.filter(
            user=user, notification_code=preference_code, channel=channel
        ).first()
        return True if row is None else row.is_enabled

    def get_quiet_hours(self, user):
        return None
