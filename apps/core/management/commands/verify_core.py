from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.core.models import PlatformSetting, SettingCategory
from apps.core.services import (
    CacheService,
    ConfigurationService,
    MaintenanceService,
    ModuleRegistryService,
)

REQUIRED_SETTINGS = (
    "platform.name",
    "platform.default_timezone",
    "platform.default_currency",
    "platform.registration_enabled",
)


class Command(BaseCommand):
    help = "Verify core database, cache, configuration and module registry integrity."

    def handle(self, *args, **options):
        failures = []
        checks = []

        def check(name, func):
            try:
                result = func()
                checks.append((name, True, result or "ok"))
            except Exception as exc:
                checks.append((name, False, f"{exc.__class__.__name__}: {exc}"))
                failures.append(name)

        check("database connectivity", lambda: connection.ensure_connection())
        check(
            "core tables",
            lambda: (PlatformSetting.objects.count(), SettingCategory.objects.count()),
        )
        check("required settings", lambda: self._required_settings())
        check("redis cache", lambda: self._cache())
        check("module registry integrity", lambda: self._modules())
        check("maintenance service", lambda: MaintenanceService().get_active_maintenance())
        check("configuration status", lambda: ConfigurationService().status())

        for name, passed, detail in checks:
            style = self.style.SUCCESS if passed else self.style.ERROR
            self.stdout.write(style(f"{'PASS' if passed else 'FAIL'} {name}: {detail}"))

        if failures:
            raise CommandError(f"Core verification failed: {', '.join(failures)}")
        self.stdout.write(self.style.SUCCESS("Core verification completed successfully."))

    def _required_settings(self):
        missing = [
            key
            for key in REQUIRED_SETTINGS
            if not PlatformSetting.objects.filter(key=key, is_active=True).exists()
        ]
        if missing:
            raise RuntimeError(f"missing settings: {', '.join(missing)}")
        return "required settings present"

    def _cache(self):
        health = CacheService().health()
        if not health.get("available"):
            raise RuntimeError(health.get("error") or "cache unavailable")
        return "redis cache available"

    def _modules(self):
        circular = ModuleRegistryService().detect_circular_dependencies()
        if circular:
            raise RuntimeError(f"circular dependencies: {circular}")
        return "module dependency graph valid"
