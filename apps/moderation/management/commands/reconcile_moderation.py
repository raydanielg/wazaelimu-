from django.core.management.base import BaseCommand

from apps.moderation.models import ModerationCase
from apps.moderation.tasks import (
    intake_resource_submission_task,
    synchronize_moderation_decision_task,
)
from apps.resources.models import ResourceSubmission


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument(
            "--enqueue",
            action="store_true",
            help="Enqueue non-destructive intake/synchronization recovery tasks. Default is report-only.",
        )

    def handle(self, *args, **options):
        enqueue = bool(options.get("enqueue"))
        missing = []
        for submission in ResourceSubmission.objects.filter(
            submission_status__in=("submitted", "under_review")
        ).iterator():
            if not ModerationCase.objects.filter(
                resource_submission_reference=submission.submission_reference
            ).exists():
                missing.append(str(submission.id))
        unsynced_cases = []
        for case in ModerationCase.objects.filter(
            resource_sync_status__in=("pending", "failed")
        ).iterator():
            decision = case.decisions.order_by("-decided_at").first()
            if decision:
                unsynced_cases.append(str(decision.id))
        validation_blocked = ModerationCase.objects.filter(
            status__in=("validation_pending", "validation_failed")
        ).count()
        if enqueue:
            for submission_id in missing:
                intake_resource_submission_task.delay(submission_id)
            for decision_id in unsynced_cases:
                synchronize_moderation_decision_task.delay(decision_id)
        self.stdout.write(
            str(
                {
                    "mode": "enqueue" if enqueue else "report_only",
                    "missing_intakes": len(missing),
                    "unsynchronized_decisions": len(unsynced_cases),
                    "validation_blocked_cases": validation_blocked,
                    "destructive_corrections": 0,
                }
            )
        )
