from django.conf import settings

from apps.notifications.providers.email.console import ConsoleEmailProvider
from apps.notifications.providers.email.smtp import SMTPProvider
from apps.notifications.providers.push.fcm import ConsolePushProvider, FCMProvider
from apps.notifications.providers.sms.provider_adapter import ConsoleSMSProvider, WebhookSMSProvider


def provider_for(channel):
    configured = getattr(settings, "NOTIFICATION_PROVIDERS", {})
    name = configured.get(channel, "console")
    if channel == "email":
        return SMTPProvider() if name == "smtp" else ConsoleEmailProvider()
    if channel == "sms":
        return WebhookSMSProvider() if name == "sms-webhook" else ConsoleSMSProvider()
    if channel == "push":
        return FCMProvider() if name == "fcm" else ConsolePushProvider()
    return ConsolePushProvider()


def provider_capabilities():
    return {ch: provider_for(ch).capabilities for ch in ("email", "sms", "push")}
