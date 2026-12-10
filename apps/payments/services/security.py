import hashlib

_SECRET_MARKERS = (
    "authorization",
    "card",
    "cvv",
    "password",
    "secret",
    "signature",
    "token",
    "credential",
)


def payload_hash(raw_body):
    return hashlib.sha256(raw_body).hexdigest()


def safe_json(value, depth=0):
    if depth > 5:
        return "[truncated]"
    if isinstance(value, dict):
        result = {}
        for key, child in value.items():
            name = str(key)
            if any(marker in name.lower() for marker in _SECRET_MARKERS):
                continue
            result[name[:80]] = safe_json(child, depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [safe_json(item, depth + 1) for item in value[:50]]
    if isinstance(value, str):
        return value[:500]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)[:500]
