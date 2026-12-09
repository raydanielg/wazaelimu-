import logging

from celery import shared_task

from apps.identity.services.session_service import SessionService

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=120)
def expire_sessions_task(self):
    try:
        count = SessionService().expire_sessions()
        return {"expired_sessions": count}
    except Exception as exc:
        logger.exception("Failed to expire identity sessions")
        raise self.retry(exc=exc) from exc
