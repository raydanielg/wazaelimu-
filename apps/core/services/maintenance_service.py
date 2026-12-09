from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import MaintenanceStateError
from apps.core.models import MaintenanceWindow
from apps.core.services.audit_service import ConfigurationAuditService
from apps.core.services.cache_service import CacheService


class MaintenanceService:
    def __init__(self, cache_service=None, audit_service=None):
        self.cache = cache_service or CacheService()
        self.audit = audit_service or ConfigurationAuditService()

    def _active_cache_key(self):
        return self.cache.build_key("active-maintenance")

    def _invalidate(self):
        transaction.on_commit(lambda: self.cache.delete(self._active_cache_key()))

    def schedule_maintenance(self, data, actor=None):
        starts_at = data["starts_at"]
        expected_ends_at = data.get("expected_ends_at")
        if expected_ends_at and expected_ends_at <= starts_at:
            raise MaintenanceStateError(
                "Expected completion must be after the maintenance start time."
            )
        with transaction.atomic():
            window = MaintenanceWindow.objects.create(
                title=data["title"],
                reason=data["reason"],
                internal_description=data.get("internal_description", ""),
                public_message=data.get("public_message", "Waza Elimu is temporarily unavailable."),
                maintenance_type=data.get("maintenance_type", "scheduled"),
                affected_scopes=data.get("affected_scopes", []),
                allowed_route_prefixes=data.get("allowed_route_prefixes", []),
                starts_at=starts_at,
                expected_ends_at=expected_ends_at,
                is_emergency=data.get("is_emergency", False),
                created_by=actor if getattr(actor, "is_authenticated", False) else None,
            )
            self.audit.record_maintenance_change(
                action="maintenance.scheduled",
                object_id=window.id,
                actor=actor,
                metadata={"title": window.title, "starts_at": starts_at.isoformat()},
            )
            self._invalidate()
        return window

    def activate_maintenance(self, id, actor=None):
        with transaction.atomic():
            window = MaintenanceWindow.objects.select_for_update().get(pk=id)
            if window.status not in ("scheduled", "expired"):
                raise MaintenanceStateError(
                    "Only scheduled maintenance can be activated.",
                    details={"status": window.status},
                )
            overlapping = MaintenanceWindow.objects.filter(status="active").exclude(pk=window.pk)
            if overlapping.exists():
                raise MaintenanceStateError("Another active maintenance window already exists.")
            window.status = "active"
            window.activated_by = actor if getattr(actor, "is_authenticated", False) else None
            window.save(update_fields=("status", "activated_by", "updated_at"))
            self.audit.record_maintenance_change(
                action="maintenance.activated",
                object_id=window.id,
                actor=actor,
                metadata={"title": window.title},
            )
            self._invalidate()
        return window

    def deactivate_maintenance(self, id, actor=None):
        with transaction.atomic():
            window = MaintenanceWindow.objects.select_for_update().get(pk=id)
            if window.status != "active":
                raise MaintenanceStateError(
                    "Only active maintenance can be deactivated.", details={"status": window.status}
                )
            window.status = "completed"
            window.actual_ended_at = timezone.now()
            window.deactivated_by = actor if getattr(actor, "is_authenticated", False) else None
            window.save(update_fields=("status", "actual_ended_at", "deactivated_by", "updated_at"))
            self.audit.record_maintenance_change(
                action="maintenance.deactivated",
                object_id=window.id,
                actor=actor,
                metadata={"title": window.title},
            )
            self._invalidate()
        return window

    def get_active_maintenance(self, scope=None):
        cached = self.cache.get(self._active_cache_key())
        now = timezone.now()
        if cached is not None:
            candidates = MaintenanceWindow.objects.filter(pk__in=cached)
        else:
            candidates = MaintenanceWindow.objects.filter(
                status="active", starts_at__lte=now
            ).order_by("starts_at")
            self.cache.set(self._active_cache_key(), [str(item.pk) for item in candidates], ttl=30)
        for window in candidates:
            scopes = window.affected_scopes or []
            if (
                scope is None
                or not scopes
                or scope in scopes
                or "global" in scopes
                or "api" in scopes
            ):
                return window
        return None

    def evaluate_request(self, path="", context=None):
        scope = "api"
        if "/admin/" in path:
            scope = "admin"
        window = self.get_active_maintenance(scope=scope)
        if window is None:
            return None
        if window.expected_ends_at and timezone.now() > window.expected_ends_at:
            return None
        return window

    def evaluate_maintenance(self, request_context=None):
        return self.evaluate_request(
            path=(request_context or {}).get("path", ""), context=request_context
        )

    def expire_maintenance_windows(self):
        now = timezone.now()
        expired = MaintenanceWindow.objects.filter(
            status__in=("scheduled", "active"), expected_ends_at__lt=now
        )
        count = expired.update(status="expired")
        if count:
            self.cache.delete(self._active_cache_key())
        return count

    def activate_due_maintenance(self):
        now = timezone.now()
        due = MaintenanceWindow.objects.filter(status="scheduled", starts_at__lte=now)
        count = 0
        for window in due:
            try:
                self.activate_maintenance(window.id, actor=None)
                count += 1
            except MaintenanceStateError:
                continue
        return count
