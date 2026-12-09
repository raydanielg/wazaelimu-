import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.access_control.models import RoleAssignmentApproval

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=2, default_retry_delay=120)
def identify_stale_role_approvals_task(self):
    try:
        cutoff = timezone.now() - timedelta(hours=48)
        count = RoleAssignmentApproval.objects.filter(decision="pending", requested_at__lt=cutoff).count()
        return {"stale_pending_approvals": count}
    except Exception as exc:
        logger.exception("Failed to identify stale RBAC approvals")
        raise self.retry(exc=exc) from exc


@shared_task
def authorization_integrity_report_task():
    from io import StringIO

    from django.core.management import call_command

    output = StringIO()
    try:
        call_command("verify_rbac", stdout=output, stderr=output)
        return {"valid": True, "report": output.getvalue()}
    except SystemExit as exc:
        return {"valid": False, "exit_code": exc.code, "report": output.getvalue()}
