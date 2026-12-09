import logging

from celery import shared_task

from apps.core.services import (
    CacheService,
    MaintenanceService,
    ModuleRegistryService,
    SettingsService,
)

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def activate_due_maintenance_task(self):
    try:
        return MaintenanceService().activate_due_maintenance()
    except Exception as exc:
        logger.exception("Failed to activate due maintenance windows")
        raise self.retry(exc=exc) from exc


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def expire_maintenance_windows_task(self):
    try:
        return MaintenanceService().expire_maintenance_windows()
    except Exception as exc:
        logger.exception("Failed to expire maintenance windows")
        raise self.retry(exc=exc) from exc


@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def warm_core_cache_task(self):
    try:
        service = SettingsService()
        return bool(service.get_public_settings())
    except Exception as exc:
        logger.exception("Core cache warming failed")
        raise self.retry(exc=exc) from exc


@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def verify_module_registry_task(self):
    try:
        return ModuleRegistryService().verify_registered_modules()
    except Exception as exc:
        logger.exception("Module registry verification failed")
        raise self.retry(exc=exc) from exc


@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def configuration_integrity_check_task(self):
    try:
        modules = ModuleRegistryService().verify_registered_modules()
        return {"modules_checked": len(modules), "cache": CacheService().health()}
    except Exception as exc:
        logger.exception("Configuration integrity check failed")
        raise self.retry(exc=exc) from exc
