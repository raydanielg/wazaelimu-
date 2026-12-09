from celery import shared_task

from apps.notifications.services.retry_service import RetryService


@shared_task(name="notifications.retry_failed")
def retry_failed_notifications(limit=100):
    return {"retried": len(RetryService().retry_eligible(limit))}
