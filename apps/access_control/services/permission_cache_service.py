import logging

from django.core.cache import cache
from django.db import transaction

logger = logging.getLogger(__name__)


class PermissionCacheService:
    ttl = 30
    namespace = "rbac"

    def version_key(self, user_id):
        return f"{self.namespace}:user-version:{user_id}"

    def user_version(self, user_id):
        try:
            version = cache.get(self.version_key(user_id))
            if version is None:
                version = 1
                cache.add(self.version_key(user_id), version, timeout=None)
            return int(version)
        except Exception:
            logger.warning("RBAC cache version unavailable", exc_info=True)
            return "cache-unavailable"

    def effective_key(self, user_id):
        return f"{self.namespace}:user:{user_id}:v{self.user_version(user_id)}:effective"

    def get_effective(self, user_id):
        try:
            return cache.get(self.effective_key(user_id))
        except Exception:
            logger.warning("RBAC cache get failed", exc_info=True)
            return None

    def set_effective(self, user_id, payload):
        try:
            cache.set(self.effective_key(user_id), payload, timeout=self.ttl)
        except Exception:
            logger.warning("RBAC cache set failed", exc_info=True)

    def invalidate_user(self, user_id):
        def bump():
            try:
                key = self.version_key(user_id)
                if not cache.add(key, 2, timeout=None):
                    cache.incr(key)
            except Exception:
                logger.warning("RBAC cache invalidation failed for user %s", user_id, exc_info=True)
        transaction.on_commit(bump)

    def invalidate_users(self, user_ids):
        for user_id in set(user_ids):
            self.invalidate_user(user_id)
