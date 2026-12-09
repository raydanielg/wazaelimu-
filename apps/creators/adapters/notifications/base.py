class CreatorNotificationAdapter:
    """Future Module 07 boundary. Module 05 records business events but never delivers notifications."""

    def onboarding_event(self, event):
        return False
