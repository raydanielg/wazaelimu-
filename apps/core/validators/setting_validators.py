import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import URLValidator, validate_email
from jsonschema import ValidationError as JSONSchemaValidationError
from jsonschema import validate as jsonschema_validate

from apps.core.constants import (
    SETTING_DATA_TYPE_BOOLEAN,
    SETTING_DATA_TYPE_DATE,
    SETTING_DATA_TYPE_DATETIME,
    SETTING_DATA_TYPE_DECIMAL,
    SETTING_DATA_TYPE_EMAIL,
    SETTING_DATA_TYPE_ENUM,
    SETTING_DATA_TYPE_INTEGER,
    SETTING_DATA_TYPE_JSON,
    SETTING_DATA_TYPE_STRING,
    SETTING_DATA_TYPE_URL,
)
from apps.core.exceptions import SettingValidationError

SETTING_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")


def validate_setting_key(key: str) -> str:
    if not SETTING_KEY_PATTERN.fullmatch(key or ""):
        raise SettingValidationError(
            "Setting keys must use lowercase dot-separated namespaces, for example platform.name.",
            details={"key": key},
        )
    return key


def validate_setting_value(
    data_type: str, value: Any, validation_schema: dict | None = None
) -> Any:
    schema = validation_schema or {}
    if value is None:
        if schema.get("required", False):
            raise SettingValidationError("This setting requires a non-null value.")
        return None

    normalized = value

    if data_type == SETTING_DATA_TYPE_STRING:
        if not isinstance(value, str):
            raise SettingValidationError("Value must be a string.")
        min_length = schema.get("min_length")
        max_length = schema.get("max_length")
        if min_length is not None and len(value) < int(min_length):
            raise SettingValidationError("Value is shorter than the configured minimum length.")
        if max_length is not None and len(value) > int(max_length):
            raise SettingValidationError("Value is longer than the configured maximum length.")
    elif data_type == SETTING_DATA_TYPE_INTEGER:
        if isinstance(value, bool) or not isinstance(value, int):
            raise SettingValidationError("Value must be an integer.")
        if "minimum" in schema and value < int(schema["minimum"]):
            raise SettingValidationError("Value is below the configured minimum.")
        if "maximum" in schema and value > int(schema["maximum"]):
            raise SettingValidationError("Value is above the configured maximum.")
    elif data_type == SETTING_DATA_TYPE_DECIMAL:
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise SettingValidationError(
                "Decimal values must be provided as a JSON number or decimal string."
            )
        try:
            decimal_value = Decimal(str(value))
        except (InvalidOperation, ValueError) as exc:
            raise SettingValidationError("Value must be a valid decimal.") from exc
        if "minimum" in schema and decimal_value < Decimal(str(schema["minimum"])):
            raise SettingValidationError("Value is below the configured minimum.")
        if "maximum" in schema and decimal_value > Decimal(str(schema["maximum"])):
            raise SettingValidationError("Value is above the configured maximum.")
        normalized = format(decimal_value, "f")
    elif data_type == SETTING_DATA_TYPE_BOOLEAN:
        if not isinstance(value, bool):
            raise SettingValidationError("Value must be a boolean.")
    elif data_type == SETTING_DATA_TYPE_JSON:
        if not isinstance(value, (dict, list)):
            raise SettingValidationError("JSON settings must contain an object or array.")
    elif data_type == SETTING_DATA_TYPE_URL:
        if not isinstance(value, str):
            raise SettingValidationError("URL values must be strings.")
        try:
            URLValidator()(value)
        except DjangoValidationError as exc:
            raise SettingValidationError("Value must be a valid absolute URL.") from exc
    elif data_type == SETTING_DATA_TYPE_EMAIL:
        if not isinstance(value, str):
            raise SettingValidationError("Email values must be strings.")
        try:
            validate_email(value)
        except DjangoValidationError as exc:
            raise SettingValidationError("Value must be a valid email address.") from exc
    elif data_type == SETTING_DATA_TYPE_DATE:
        if isinstance(value, datetime):
            raise SettingValidationError("Date values must not include a time component.")
        if isinstance(value, date):
            normalized = value.isoformat()
        elif isinstance(value, str):
            try:
                date.fromisoformat(value)
            except ValueError as exc:
                raise SettingValidationError("Date values must use ISO format YYYY-MM-DD.") from exc
        else:
            raise SettingValidationError("Date values must be ISO strings.")
    elif data_type == SETTING_DATA_TYPE_DATETIME:
        if isinstance(value, datetime):
            normalized = value.isoformat()
        elif isinstance(value, str):
            try:
                datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError as exc:
                raise SettingValidationError("Datetime values must use ISO 8601 format.") from exc
        else:
            raise SettingValidationError("Datetime values must be ISO strings.")
    elif data_type == SETTING_DATA_TYPE_ENUM:
        choices = schema.get("choices") or schema.get("enum_values") or []
        if not isinstance(value, str) or value not in choices:
            raise SettingValidationError(
                "Value must be one of the configured enum choices.", details={"choices": choices}
            )
    else:
        raise SettingValidationError(
            "Unsupported setting data type.", details={"data_type": data_type}
        )

    json_schema = schema.get("json_schema")
    if json_schema:
        try:
            jsonschema_validate(instance=normalized, schema=json_schema)
        except JSONSchemaValidationError as exc:
            raise SettingValidationError(
                "Value does not satisfy the configured JSON schema.",
                details={"reason": exc.message},
            ) from exc

    return normalized
