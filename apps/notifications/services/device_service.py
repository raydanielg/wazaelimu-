from django.utils import timezone

from apps.notifications.exceptions import NotificationPermissionDenied, NotificationValidationError
from apps.notifications.models import NotificationDevice


class DeviceService:
    def register(self, user, data):
        token = data.get("device_token", "")
        if len(token) < 8:
            raise NotificationValidationError("A valid device token is required.")
        for old in NotificationDevice.objects.filter(
            token_fingerprint=__import__(
                "apps.identity.services.utils", fromlist=["secret_digest"]
            ).secret_digest(token),
            is_active=True,
        ):
            old.revoked_at = timezone.now()
            old.is_active = False
            old.save()
        d = NotificationDevice(
            user=user,
            installation_id=data.get("installation_id") or __import__("uuid").uuid4(),
            platform=data.get("platform", ""),
            provider=data.get("provider", "fcm"),
            app_version=data.get("app_version", ""),
            device_model=data.get("device_model", ""),
            locale=data.get("locale", "en"),
        )
        d.set_token(token)
        d.save()
        return d

    def revoke(self, user, device, all_devices=False):
        qs = (
            NotificationDevice.objects.filter(user=user, is_active=True)
            if all_devices
            else NotificationDevice.objects.filter(id=device.id, user=user)
        )
        if not all_devices and not qs.exists():
            raise NotificationPermissionDenied("Device ownership is required.")
        qs.update(is_active=False, revoked_at=timezone.now())
