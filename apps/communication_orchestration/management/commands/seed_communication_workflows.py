from django.core.management.base import BaseCommand

from apps.communication_orchestration.models import CommunicationWorkflow
from apps.communication_orchestration.services.workflows import (
    CommunicationWorkflowService,
)
from apps.notifications.models import NotificationEventDefinition, NotificationTemplate

DEFAULTS = (
    (
        "payment-captured-customer",
        "Verified purchase confirmation",
        "payment.captured",
        "payment.success",
        "Order payment was authoritatively captured.",
    ),
    (
        "payment-failed-customer",
        "Payment failure notice",
        "payment.failed",
        "payment.failed",
        "Payment attempt failed.",
    ),
    (
        "refund-completed-customer",
        "Completed refund notice",
        "refund.completed",
        "payment.refund.completed",
        "Refund was authoritatively completed.",
    ),
)


class Command(BaseCommand):
    help = "Create disabled draft workflows for available Module 07 payment templates."

    def handle(self, *args, **options):
        created = 0
        skipped = 0
        for key, name, event_type, template_key, purpose in DEFAULTS:
            if CommunicationWorkflow.objects.filter(workflow_key=key).exists():
                skipped += 1
                continue
            if not NotificationEventDefinition.objects.filter(
                event_code=template_key, owning_module="payments", is_active=True
            ).exists() or not NotificationTemplate.objects.filter(
                code=template_key, owning_module="payments", status="published"
            ).exists():
                self.stdout.write(self.style.WARNING(f"Skipped {key}: Module 07 template unavailable."))
                skipped += 1
                continue
            CommunicationWorkflowService().create(
                actor=None,
                data={
                    "workflow_key": key,
                    "name": name,
                    "description": "Disabled by default; requires operations approval and Module 07 readiness.",
                    "source_module": "payments",
                    "event_type": event_type,
                    "notification_event_code": template_key,
                    "communication_category": "transactional",
                    "purpose": purpose,
                },
            )
            created += 1
        self.stdout.write(f"Created {created} disabled workflows; skipped {skipped}.")
