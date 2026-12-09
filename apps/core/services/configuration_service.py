from django.db import connection

from apps.core.models import (
    FeatureFlag,
    MaintenanceWindow,
    ModuleRegistry,
    PlatformPolicy,
    PlatformSetting,
)
from apps.core.services.cache_service import CacheService


class ConfigurationService:
    def __init__(self, cache_service=None):
        self.cache = cache_service or CacheService()

    def status(self):
        database_ok = True
        database_error = None
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception as exc:
            database_ok = False
            database_error = exc.__class__.__name__
        return {
            "database": {"available": database_ok, "error": database_error},
            "cache": self.cache.health(),
            "counts": {
                "settings": PlatformSetting.objects.count() if database_ok else 0,
                "feature_flags": FeatureFlag.objects.count() if database_ok else 0,
                "modules": ModuleRegistry.objects.count() if database_ok else 0,
                "policies": PlatformPolicy.objects.count() if database_ok else 0,
                "active_maintenance": MaintenanceWindow.objects.filter(status="active").count()
                if database_ok
                else 0,
            },
        }
