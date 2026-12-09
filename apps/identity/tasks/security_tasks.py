import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.identity.models import PasswordResetGrant, SecurityEvent

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=300)
def clean_expired_reset_grants_task(self):
    try:
        count, _ = PasswordResetGrant.objects.filter(
            expires_at__lt=timezone.now() - timedelta(days=1)
        ).delete()
        return {"deleted_reset_grants": count}
    except Exception as exc:
        logger.exception("Failed to clean expired reset grants")
        raise self.retry(exc=exc) from exc


@shared_task(bind=True, max_retries=3, default_retry_delay=300)
def clean_old_security_events_task(self, retention_days=180):
    try:
        cutoff = timezone.now() - timedelta(days=retention_days)
        count, _ = SecurityEvent.objects.filter(occurred_at__lt=cutoff).delete()
        return {"deleted_security_events": count}
    except Exception as exc:
        logger.exception("Failed to clean old security events")
        raise self.retry(exc=exc) from exc
