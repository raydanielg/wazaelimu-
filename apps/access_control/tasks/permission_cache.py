import logging

from celery import shared_task
from django.core.cache import cache

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def permission_cache_health_task(self):
    try:
        key = "rbac:healthcheck"
        cache.set(key, "ok", 10)
        healthy = cache.get(key) == "ok"
        cache.delete(key)
        return {"cache_healthy": healthy}
    except Exception as exc:
        logger.exception("RBAC cache health check failed")
        raise self.retry(exc=exc) from exc
