import ipaddress
import re
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError

LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def normalize_domain(value):
    raw = str(value or "").strip()
    if not raw or any(character in raw for character in (":", "/", "\\", "@", "?", "#", "*")):
        raise ValidationError("Enter a hostname only; schemes, paths and wildcards are not allowed.")
    try:
        normalized = raw.rstrip(".").encode("idna").decode("ascii").lower()
        ipaddress.ip_address(normalized)
    except (UnicodeError, ValueError) as exc:
        if isinstance(exc, UnicodeError):
            raise ValidationError("Domain name is invalid.") from exc
    else:
        raise ValidationError("IP address allowlist entries are not supported.")
    labels = normalized.split(".")
    if (
        len(normalized) > 253
        or len(labels) < 2
        or any(not LABEL.fullmatch(label) for label in labels)
        or normalized in {"localhost", "localhost.localdomain"}
        or normalized.endswith((".localhost", ".local", ".internal"))
    ):
        raise ValidationError("Domain name is invalid or not publicly routable.")
    return normalized


def normalize_origin(value):
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlsplit(raw)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValidationError("Origin is invalid.") from exc
    if (
        parsed.scheme not in {"https", "http"}
        or not hostname
        or parsed.username
        or parsed.password
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ValidationError("Origin must be an absolute web origin without path or credentials.")
    local_dev_origin = (
        settings.DEBUG and hostname.lower() in {"localhost", "127.0.0.1", "::1"}
    )
    if parsed.scheme != "https" and not local_dev_origin:
        raise ValidationError("Embed origins must use HTTPS.")
    if port not in {None, 443} and not (local_dev_origin and port):
        raise ValidationError("Non-standard embed origin ports are not allowed.")
    if local_dev_origin:
        return hostname.lower()
    return normalize_domain(hostname)
