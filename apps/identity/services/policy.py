from apps.core.exceptions import SettingNotFoundError
from apps.core.services.policy_service import PolicyService


def identity_policy_configuration(key):
    try:
        result = PolicyService().evaluate_policy(key)
    except SettingNotFoundError:
        return {}
    if not result.get("active"):
        return {}
    return result.get("configuration") or {}


def policy_value(key, name, default):
    value = identity_policy_configuration(key).get(name, default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def policy_flag(key, name, default=False):
    value = identity_policy_configuration(key).get(name, default)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)
