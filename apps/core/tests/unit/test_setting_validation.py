from datetime import UTC, date, datetime

import pytest

from apps.core.exceptions import SettingValidationError
from apps.core.validators.setting_validators import validate_setting_key, validate_setting_value


def test_setting_key_must_use_safe_dot_namespace():
    assert validate_setting_key("platform.name") == "platform.name"
    for key in (
        "Platform.Name",
        "platform",
        "platform..name",
        "platform-name",
        "platform.name;drop",
    ):
        with pytest.raises(SettingValidationError):
            validate_setting_key(key)


@pytest.mark.parametrize(
    ("data_type", "value", "schema"),
    [
        ("string", "Waza Elimu", {"min_length": 2, "max_length": 30}),
        ("integer", 10, {"minimum": 1, "maximum": 20}),
        ("decimal", "10.50", {"minimum": "1", "maximum": "20"}),
        ("boolean", True, {}),
        ("json", {"enabled": True}, {}),
        ("url", "https://example.com", {}),
        ("email", "support@example.com", {}),
        ("date", "2026-01-01", {}),
        ("datetime", "2026-01-01T10:00:00+03:00", {}),
        ("enum", "active", {"choices": ["active", "maintenance"]}),
    ],
)
def test_supported_setting_types_accept_valid_values(data_type, value, schema):
    assert validate_setting_value(data_type, value, schema) is not None


@pytest.mark.parametrize(
    ("data_type", "value", "schema"),
    [
        ("string", 123, {}),
        ("integer", True, {}),
        ("decimal", "not-a-number", {}),
        ("boolean", "true", {}),
        ("json", "{}", {}),
        ("url", "not a url", {}),
        ("email", "not-an-email", {}),
        ("date", "01/01/2026", {}),
        ("datetime", "not-a-date", {}),
        ("enum", "missing", {"choices": ["active"]}),
    ],
)
def test_supported_setting_types_reject_invalid_values(data_type, value, schema):
    with pytest.raises(SettingValidationError):
        validate_setting_value(data_type, value, schema)


def test_date_and_datetime_objects_are_normalized():
    assert validate_setting_value("date", date(2026, 1, 2), {}) == "2026-01-02"
    assert validate_setting_value("datetime", datetime(2026, 1, 2, tzinfo=UTC), {}).startswith(
        "2026-01-02T"
    )


def test_json_schema_is_enforced_without_executing_input():
    schema = {
        "json_schema": {
            "type": "object",
            "required": ["enabled"],
            "properties": {"enabled": {"type": "boolean"}},
        }
    }
    assert validate_setting_value("json", {"enabled": True}, schema) == {"enabled": True}
    with pytest.raises(SettingValidationError):
        validate_setting_value("json", {"enabled": "yes"}, schema)
