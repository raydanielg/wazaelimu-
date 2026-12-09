import logging

from celery import shared_task

from apps.access_control.services.role_assignment_service import RoleAssignmentService

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=120)
def expire_role_assignments_task(self):
    try:
        return {"expired_assignments": RoleAssignmentService().expire_assignments()}
    except Exception as exc:
        logger.exception("Failed to expire role assignments")
        raise self.retry(exc=exc) from exc
