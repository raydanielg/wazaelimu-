import hashlib
import json
import logging
from typing import Any

from django.core.cache import cache

logger = logging.getLogger(__name__)


class CacheService:
    namespace = "core"

    def build_key(self, name: str, *parts: object, version: int | str | None = None) -> str:
        raw = json.dumps([name, *parts], sort_keys=True, default=str)
        digest = hashlib.sha256(raw.encode()).hexdigest()[:24]
        version_part = f":v{version}" if version is not None else ""
        return f"{self.namespace}:{name}{version_part}:{digest}"

    def get(self, key: str, default=None):
        try:
            return cache.get(key, default)
        except Exception:
            logger.warning("Cache get failed for key %s", key, exc_info=True)
            return default

    def set(self, key: str, value: Any, ttl: int | None = None) -> bool:
        try:
            cache.set(key, value, timeout=ttl)
            return True
        except Exception:
            logger.warning("Cache set failed for key %s", key, exc_info=True)
            return False

    def delete(self, key: str) -> None:
        try:
            cache.delete(key)
        except Exception:
            logger.warning("Cache delete failed for key %s", key, exc_info=True)

    def health(self) -> dict:
        probe_key = self.build_key("health", "probe")
        try:
            cache.set(probe_key, "ok", timeout=10)
            return {"available": cache.get(probe_key) == "ok", "backend": "redis"}
        except Exception as exc:
            return {"available": False, "backend": "redis", "error": exc.__class__.__name__}

    def warm(self, warmers: dict[str, tuple[Any, int]]) -> int:
        warmed = 0
        for key, (value, ttl) in warmers.items():
            if self.set(key, value, ttl):
                warmed += 1
        return warmed
