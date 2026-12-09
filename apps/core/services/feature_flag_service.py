import hashlib
import logging

from django.conf import settings as django_settings
from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import FeatureFlagValidationError
from apps.core.models import FeatureFlag
from apps.core.services.audit_service import ConfigurationAuditService
from apps.core.services.cache_service import CacheService

logger = logging.getLogger(__name__)

_ALLOWED_TARGETING_KEYS = {"user_ids", "institution_ids", "roles", "audit_evaluations"}


class FeatureFlagService:
    def __init__(self, cache_service=None, audit_service=None):
        self.cache = cache_service or CacheService()
        self.audit = audit_service or ConfigurationAuditService()

    def _cache_key(self, key):
        return self.cache.build_key("feature-flag", key)

    def validate_targeting_rules(self, rules):
        if rules in (None, ""):
            return {}
        if not isinstance(rules, dict):
            raise FeatureFlagValidationError("Targeting rules must be a JSON object.")
        unknown = set(rules) - _ALLOWED_TARGETING_KEYS
        if unknown:
            raise FeatureFlagValidationError(
                "Unsupported targeting rule keys.", details={"unknown_keys": sorted(unknown)}
            )
        for list_key in ("user_ids", "institution_ids", "roles"):
            if list_key in rules and (
                not isinstance(rules[list_key], list)
                or not all(isinstance(item, (str, int)) for item in rules[list_key])
            ):
                raise FeatureFlagValidationError(
                    f"{list_key} must be a list of stable identifiers."
                )
        if "audit_evaluations" in rules and not isinstance(rules["audit_evaluations"], bool):
            raise FeatureFlagValidationError("audit_evaluations must be a boolean.")
        return rules

    def _serialize(self, flag):
        return {
            "key": flag.key,
            "is_enabled": flag.is_enabled,
            "environment": flag.environment,
            "rollout_percentage": flag.rollout_percentage,
            "targeting_rules": flag.targeting_rules,
            "starts_at": flag.starts_at.isoformat() if flag.starts_at else None,
            "ends_at": flag.ends_at.isoformat() if flag.ends_at else None,
            "default_value": flag.default_value,
            "is_public": flag.is_public,
        }

    def get_flag_configuration(self, key):
        cached = self.cache.get(self._cache_key(key))
        if cached is not None:
            return cached
        flag = FeatureFlag.objects.filter(key=key).first()
        if flag is None:
            return None
        data = self._serialize(flag)
        self.cache.set(self._cache_key(key), data, ttl=60)
        return data

    def _environment_matches(self, flag):
        return flag["environment"] == "all" or flag["environment"] == getattr(
            django_settings, "ENVIRONMENT", "development"
        )

    def _time_window_matches(self, flag):
        now = timezone.now()
        starts_at = flag["starts_at"]
        ends_at = flag["ends_at"]
        if starts_at:
            starts_at = (
                timezone.datetime.fromisoformat(starts_at.replace("Z", "+00:00"))
                if isinstance(starts_at, str)
                else starts_at
            )
            if now < starts_at:
                return False
        if ends_at:
            ends_at = (
                timezone.datetime.fromisoformat(ends_at.replace("Z", "+00:00"))
                if isinstance(ends_at, str)
                else ends_at
            )
            if now > ends_at:
                return False
        return True

    def _targeted(self, flag, context):
        rules = flag.get("targeting_rules") or {}
        user_id = str(context.get("user_id", "")) if context else ""
        institution_id = str(context.get("institution_id", "")) if context else ""
        role = str(context.get("role", "")) if context else ""
        return bool(
            (user_id and user_id in {str(item) for item in rules.get("user_ids", [])})
            or (
                institution_id
                and institution_id in {str(item) for item in rules.get("institution_ids", [])}
            )
            or (role and role in {str(item) for item in rules.get("roles", [])})
        )

    def _rollout_matches(self, key, rollout, context):
        if rollout >= 100:
            return True
        if rollout <= 0:
            return False
        stable_subject = "anonymous"
        if context:
            stable_subject = str(
                context.get("user_id")
                or context.get("institution_id")
                or context.get("session_id")
                or "anonymous"
            )
        bucket = int(hashlib.sha256(f"{key}:{stable_subject}".encode()).hexdigest()[:8], 16) % 100
        return bucket < rollout

    def evaluate_flag(self, key, context=None, default=False):
        try:
            flag = self.get_flag_configuration(key)
            if flag is None:
                return default
            fallback = bool(flag.get("default_value", default))
            if not flag.get("is_enabled", False):
                return fallback
            if not self._environment_matches(flag) or not self._time_window_matches(flag):
                return fallback
            if self._targeted(flag, context or {}):
                result = True
            else:
                result = self._rollout_matches(
                    key, int(flag.get("rollout_percentage", 0)), context or {}
                )
            if (flag.get("targeting_rules") or {}).get("audit_evaluations"):
                actor = (context or {}).get("actor")
                self.audit.record_feature_flag_change(
                    action="feature_flag.evaluated",
                    object_id=key,
                    actor=actor,
                    metadata={"key": key, "result": result},
                )
            return result
        except Exception:
            logger.exception("Feature flag evaluation failed for %s", key)
            return default

    def _invalidate_after_commit(self, key):
        transaction.on_commit(lambda: self.cache.delete(self._cache_key(key)))

    def create_or_update_flag(self, data, actor=None):
        rules = self.validate_targeting_rules(data.get("targeting_rules", {}))
        rollout = int(data.get("rollout_percentage", 0))
        if rollout < 0 or rollout > 100:
            raise FeatureFlagValidationError("Rollout percentage must be between 0 and 100.")
        starts_at = data.get("starts_at")
        ends_at = data.get("ends_at")
        if starts_at and ends_at and ends_at <= starts_at:
            raise FeatureFlagValidationError("End time must be after start time.")
        with transaction.atomic():
            defaults = {
                "name": data["name"],
                "description": data.get("description", ""),
                "is_enabled": data.get("is_enabled", False),
                "environment": data.get("environment", "all"),
                "rollout_percentage": rollout,
                "targeting_rules": rules,
                "starts_at": starts_at,
                "ends_at": ends_at,
                "default_value": data.get("default_value", False),
                "is_public": data.get("is_public", False),
            }
            flag, created = FeatureFlag.objects.update_or_create(key=data["key"], defaults=defaults)
            self.audit.record_feature_flag_change(
                action="feature_flag.created" if created else "feature_flag.updated",
                object_id=flag.id,
                actor=actor,
                metadata={
                    "key": flag.key,
                    "is_enabled": flag.is_enabled,
                    "rollout_percentage": flag.rollout_percentage,
                },
            )
            self._invalidate_after_commit(flag.key)
        return flag

    def enable_flag(self, key, actor=None):
        return self._set_enabled(key, True, actor)

    def disable_flag(self, key, actor=None):
        return self._set_enabled(key, False, actor)

    def _set_enabled(self, key, enabled, actor):
        with transaction.atomic():
            flag = FeatureFlag.objects.select_for_update().get(key=key)
            flag.is_enabled = enabled
            if enabled and flag.rollout_percentage == 0 and not flag.targeting_rules:
                flag.rollout_percentage = 100
                flag.save(update_fields=("is_enabled", "rollout_percentage", "updated_at"))
            else:
                flag.save(update_fields=("is_enabled", "updated_at"))
            self.audit.record_feature_flag_change(
                action="feature_flag.enabled" if enabled else "feature_flag.disabled",
                object_id=flag.id,
                actor=actor,
                metadata={"key": key},
            )
            self._invalidate_after_commit(key)
        return flag

    def update_rollout(self, key, percentage, actor=None):
        percentage = int(percentage)
        if percentage < 0 or percentage > 100:
            raise FeatureFlagValidationError("Rollout percentage must be between 0 and 100.")
        with transaction.atomic():
            flag = FeatureFlag.objects.select_for_update().get(key=key)
            flag.rollout_percentage = percentage
            flag.save(update_fields=("rollout_percentage", "updated_at"))
            self.audit.record_feature_flag_change(
                action="feature_flag.rollout_updated",
                object_id=flag.id,
                actor=actor,
                metadata={"key": key, "rollout_percentage": percentage},
            )
            self._invalidate_after_commit(key)
        return flag
