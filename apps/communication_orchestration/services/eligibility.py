from apps.notifications.adapters.preferences.module_04_adapter import (
    Module04NotificationPreferenceAdapter,
)
from apps.notifications.models import NotificationEventDefinition


class CommunicationEligibilityService:
    def __init__(self, *, preferences=None):
        self.preferences = preferences or Module04NotificationPreferenceAdapter()

    def evaluate(self, *, workflow, recipient):
        if workflow.status != "enabled":
            return {"status": "blocked", "reason": "WORKFLOW_DISABLED"}
        if workflow.communication_category in {"marketing", "engagement"}:
            return {"status": "blocked", "reason": "POLICY_NOT_APPROVED"}
        if workflow.requires_consent:
            return {"status": "blocked", "reason": "CONSENT_NOT_ESTABLISHED"}
        if (
            not recipient.is_active
            or recipient.account_status not in {"active", "pending_verification"}
        ):
            return {"status": "blocked", "reason": "ACCOUNT_INACTIVE"}

        definition = (
            NotificationEventDefinition.objects.filter(
                event_code=workflow.notification_event_code, is_active=True
            )
            .select_related("category")
            .first()
        )
        if not definition:
            return {"status": "eligible", "reason": ""}
        if definition.category.is_mandatory:
            return {"status": "eligible", "reason": ""}
        if not any(
            self.preferences.is_enabled(
                recipient, definition.category.code, channel
            )
            for channel in definition.supported_channels
        ):
            return {"status": "suppressed", "reason": "USER_PREFERENCE_DISABLED"}
        return {"status": "eligible", "reason": ""}
