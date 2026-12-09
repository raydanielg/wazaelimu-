from celery import shared_task

from apps.moderation.models import ModerationDecision
from apps.moderation.services import DecisionService, IntakeService


@shared_task(bind=True, max_retries=3)
def intake_resource_submission_task(self, submission_id):
    case = IntakeService().intake_submission(submission_id)
    return {"case_reference": case.case_reference, "status": case.status}


@shared_task(
    bind=True, max_retries=3, autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True
)
def synchronize_moderation_decision_task(self, decision_id):
    decision = ModerationDecision.objects.filter(id=decision_id).first()
    if not decision:
        return {"missing": True}
    DecisionService().synchronize_resource(decision, raise_errors=True)
    return {"decision_id": decision_id, "sync_status": decision.resource_sync_status}


@shared_task
def reconcile_moderation_decisions_task():
    count = 0
    for decision in ModerationDecision.objects.filter(
        resource_sync_status__in=("pending", "failed")
    )[:100]:
        synchronize_moderation_decision_task.delay(str(decision.id))
        count += 1
    return {"queued": count}
