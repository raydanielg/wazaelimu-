from django.db.models import Q
from django.utils import timezone

from apps.notifications.models import NotificationSuppression


class SuppressionService:
    def create(
        self,
        *,
        reason_code,
        user=None,
        category=None,
        channel="",
        destination_digest="",
        expires_at=None,
    ):
        return NotificationSuppression.objects.create(
            user=user,
            category=category,
            channel=channel or "",
            destination_digest=destination_digest or "",
            reason_code=reason_code,
            expires_at=expires_at,
            active=True,
        )

    def lift(self, suppression):
        suppression.active = False
        suppression.save(update_fields=("active", "updated_at"))
        return suppression

    def is_suppressed(self, *, user, category, channel):
        now = timezone.now()
        query = (
            Q(user=user) | Q(user__isnull=True),
            Q(category=category) | Q(category__isnull=True),
            Q(channel=channel) | Q(channel=""),
        )
        return (
            NotificationSuppression.objects.filter(*query, active=True)
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
            .exists()
        )
