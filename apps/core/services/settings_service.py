import hashlib
import json

from django.db import transaction

from apps.core.exceptions import (
    ProtectedConfigurationError,
    SettingNotFoundError,
    SettingValidationError,
    SettingVersionConflictError,
)
from apps.core.middleware.request_context_middleware import get_correlation_id
from apps.core.models import PlatformSetting, SettingRevision
from apps.core.services.audit_service import ConfigurationAuditService
from apps.core.services.cache_service import CacheService
from apps.core.validators.setting_validators import validate_setting_key, validate_setting_value


def _canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _redacted_value(value):
    fingerprint = hashlib.sha256(_canonical_json(value).encode()).hexdigest()[:16]
    return {"redacted": True, "sha256": fingerprint}


class SettingsService:
    def __init__(self, cache_service=None, audit_service=None):
        self.cache = cache_service or CacheService()
        self.audit = audit_service or ConfigurationAuditService()

    def _version_index_key(self, key):
        return self.cache.build_key("setting-version", key)

    def _setting_cache_key(self, key, version):
        return self.cache.build_key("setting", key, version=version)

    def _public_cache_key(self):
        return self.cache.build_key("public-settings")

    def invalidate_setting_cache(self, key):
        self.cache.delete(self._version_index_key(key))
        self.cache.delete(self._public_cache_key())

    def _cache_after_commit(self, setting):
        def write_cache():
            self.cache.set(
                self._version_index_key(setting.key), setting.version, ttl=setting.cache_ttl
            )
            if not setting.is_sensitive:
                self.cache.set(
                    self._setting_cache_key(setting.key, setting.version),
                    setting.current_value,
                    ttl=setting.cache_ttl,
                )
            self.cache.delete(self._public_cache_key())

        transaction.on_commit(write_cache)

    def get_setting(self, key, default=None):
        validate_setting_key(key)
        version = self.cache.get(self._version_index_key(key))
        if version is not None:
            cached = self.cache.get(self._setting_cache_key(key, version), default=None)
            if cached is not None:
                return cached

        setting = (
            PlatformSetting.objects.filter(key=key, is_active=True)
            .only("current_value", "cache_ttl", "version", "is_sensitive")
            .first()
        )
        if setting is None:
            return default
        self._cache_after_commit(setting)
        return setting.current_value

    def get_private_setting(self, key):
        try:
            return PlatformSetting.objects.select_related("category").get(key=key, is_active=True)
        except PlatformSetting.DoesNotExist as exc:
            raise SettingNotFoundError("Setting not found.", details={"key": key}) from exc

    def get_public_settings(self):
        cached = self.cache.get(self._public_cache_key())
        if cached is not None:
            return cached
        settings_qs = PlatformSetting.objects.filter(
            is_active=True, is_public=True, is_sensitive=False
        ).select_related("category")
        data = {item.key: item.current_value for item in settings_qs}
        self.cache.set(self._public_cache_key(), data, ttl=60)
        return data

    def _validate_setting_payload(
        self, *, key, data_type, value, schema, sensitive=False, required=False
    ):
        validate_setting_key(key)
        if (
            sensitive
            and isinstance(value, str)
            and value
            and not value.startswith(("env:", "secret:"))
        ):
            raise SettingValidationError(
                "Sensitive settings must store a reference such as env:VARIABLE_NAME or secret:provider/path, not the secret value."
            )
        schema = dict(schema or {})
        if required:
            schema["required"] = True
        return validate_setting_value(data_type, value, schema)

    def create_setting(self, data, actor=None):
        schema = data.get("validation_schema") or {}
        normalized_default = self._validate_setting_payload(
            key=data["key"],
            data_type=data.get("data_type", "string"),
            value=data.get("default_value"),
            schema=schema,
            sensitive=data.get("is_sensitive", False),
            required=data.get("is_required", False),
        )
        normalized_current = self._validate_setting_payload(
            key=data["key"],
            data_type=data.get("data_type", "string"),
            value=data.get("current_value", normalized_default),
            schema=schema,
            sensitive=data.get("is_sensitive", False),
            required=data.get("is_required", False),
        )

        with transaction.atomic():
            setting = PlatformSetting.objects.create(
                category=data["category"],
                key=data["key"],
                name=data["name"],
                description=data.get("description", ""),
                data_type=data.get("data_type", "string"),
                default_value=normalized_default,
                current_value=normalized_current,
                validation_schema=schema,
                is_public=data.get("is_public", False),
                is_editable=data.get("is_editable", True),
                is_required=data.get("is_required", False),
                is_sensitive=data.get("is_sensitive", False),
                is_active=data.get("is_active", True),
                cache_ttl=data.get("cache_ttl", 300),
                created_by=actor if getattr(actor, "is_authenticated", False) else None,
                updated_by=actor if getattr(actor, "is_authenticated", False) else None,
            )
            new_value = (
                _redacted_value(setting.current_value)
                if setting.is_sensitive
                else setting.current_value
            )
            SettingRevision.objects.create(
                setting=setting,
                version=setting.version,
                previous_value=None,
                new_value=new_value,
                change_reason=data.get("change_reason", "Initial configuration."),
                actor=actor if getattr(actor, "is_authenticated", False) else None,
                source=data.get("source", "api"),
                correlation_id=get_correlation_id() or "",
            )
            self.audit.record_configuration_change(
                action="setting.created",
                object_id=setting.id,
                actor=actor,
                metadata={"key": setting.key, "version": setting.version},
            )
            self._cache_after_commit(setting)
        return setting

    def update_setting(
        self, key, value, actor=None, reason="", expected_version=None, source="api"
    ):
        validate_setting_key(key)
        with transaction.atomic():
            setting = (
                PlatformSetting.objects.select_for_update()
                .select_related("category")
                .filter(key=key, is_active=True)
                .first()
            )
            if setting is None:
                raise SettingNotFoundError("Setting not found.", details={"key": key})
            if not setting.is_editable:
                raise ProtectedConfigurationError("This setting is protected and cannot be edited.")
            if expected_version is None or int(expected_version) != setting.version:
                raise SettingVersionConflictError(
                    details={
                        "current_version": setting.version,
                        "expected_version": expected_version,
                    }
                )

            previous_value = setting.current_value
            normalized_value = self._validate_setting_payload(
                key=setting.key,
                data_type=setting.data_type,
                value=value,
                schema=setting.validation_schema,
                sensitive=setting.is_sensitive,
                required=setting.is_required,
            )
            setting.current_value = normalized_value
            setting.version += 1
            setting.updated_by = actor if getattr(actor, "is_authenticated", False) else None
            setting.save(update_fields=("current_value", "version", "updated_by", "updated_at"))

            revision_previous = (
                _redacted_value(previous_value) if setting.is_sensitive else previous_value
            )
            revision_new = (
                _redacted_value(normalized_value) if setting.is_sensitive else normalized_value
            )
            SettingRevision.objects.create(
                setting=setting,
                version=setting.version,
                previous_value=revision_previous,
                new_value=revision_new,
                change_reason=reason,
                actor=setting.updated_by,
                source=source,
                correlation_id=get_correlation_id() or "",
            )
            self.audit.record_configuration_change(
                action="setting.updated",
                object_id=setting.id,
                actor=actor,
                metadata={"key": setting.key, "version": setting.version, "reason": reason},
            )
            self._cache_after_commit(setting)
        return setting

    def get_setting_history(self, key):
        setting = self.get_private_setting(key)
        return setting.revisions.select_related("actor").order_by("-created_at")

    def rollback_setting(self, key, version, actor=None, reason=""):
        setting = self.get_private_setting(key)
        revision = setting.revisions.filter(version=version).first()
        if revision is None:
            raise SettingNotFoundError(
                "Requested setting revision was not found.",
                details={"key": key, "version": version},
            )
        if setting.is_sensitive:
            raise SettingValidationError(
                "Sensitive setting rollback is not supported because historical values are redacted."
            )
        return self.update_setting(
            key,
            revision.new_value,
            actor=actor,
            reason=reason or f"Rollback to version {version}.",
            expected_version=setting.version,
            source="rollback",
        )

    def validate_setting(self, key, value):
        setting = self.get_private_setting(key)
        return validate_setting_value(setting.data_type, value, setting.validation_schema)
