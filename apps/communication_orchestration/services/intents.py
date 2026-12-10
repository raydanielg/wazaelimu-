from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.communication_orchestration.models import CommunicationIntent
from apps.communication_orchestration.services.module07_adapter import (
    Module07HandoffAdapter,
)


class CommunicationIntentService:
    MAX_ATTEMPTS = 5

    def __init__(self, *, adapter=None):
        self.adapter = adapter or Module07HandoffAdapter()

    @transaction.atomic
    def handoff(self, intent_id):
        intent = (
            CommunicationIntent.objects.select_for_update()
            .select_related("execution__workflow", "execution__source_event", "recipient")
            .filter(pk=intent_id)
            .first()
        )
        if intent is None:
            return None
        if intent.integration_status in {"accepted", "suppressed", "permanent_failure"}:
            return intent
        if intent.integration_status == "retryable_failure" and intent.attempts >= self.MAX_ATTEMPTS:
            intent.integration_status = "permanent_failure"
            intent.integration_reason = "RETRY_LIMIT_REACHED"
            intent.save(update_fields=("integration_status", "integration_reason", "updated_at"))
            return intent

        result = self.adapter.submit(intent)
        intent.attempts += 1
        intent.integration_status = result["status"]
        intent.integration_reason = result.get("reason", "")
        if result["status"] == "accepted":
            intent.notification_reference = result["notification_reference"]
            intent.accepted_at = result["accepted_at"]
            intent.integration_reason = ""
        elif result["status"] == "retryable_failure":
            intent.next_attempt_at = timezone.now() + timedelta(
                seconds=min(3600, 30 * 2 ** min(intent.attempts, 7))
            )
            if intent.attempts >= self.MAX_ATTEMPTS:
                intent.integration_status = "permanent_failure"
                intent.integration_reason = "RETRY_LIMIT_REACHED"
        intent.save()
        return intent

    def process_pending(self, limit=50):
        ids = list(
            CommunicationIntent.objects.filter(
                integration_status="pending", next_attempt_at__lte=timezone.now()
            )
            .order_by("next_attempt_at")
            .values_list("pk", flat=True)[:limit]
        )
        return sum(bool(self.handoff(intent_id)) for intent_id in ids)

    def retry(self, intent_id):
        intent = CommunicationIntent.objects.filter(pk=intent_id).first()
        if not intent or intent.integration_status not in {
            "blocked",
            "retryable_failure",
        }:
            return intent
        intent.integration_status = "pending"
        intent.next_attempt_at = timezone.now()
        intent.save(update_fields=("integration_status", "next_attempt_at", "updated_at"))
        return self.handoff(intent.pk)
