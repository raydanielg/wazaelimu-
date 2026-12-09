import re
from urllib.parse import urlparse

from django.core.exceptions import ValidationError

from apps.creators.constants import DEFAULT_APPLICATION_DATA_KEYS

CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
HTML_MARKUP = re.compile(r"<\s*/?\s*[a-zA-Z][^>]*>|javascript\s*:", re.I)


def clean_text(value, field, maximum=1000, minimum=0, allow_markup=False):
    value = (value or "").strip()
    if len(value) > maximum:
        raise ValidationError({field: [f"Must not exceed {maximum} characters."]})
    if len(value) < minimum:
        raise ValidationError({field: [f"Must contain at least {minimum} characters."]})
    if CONTROL_CHARS.search(value):
        raise ValidationError({field: ["Control characters are not allowed."]})
    if not allow_markup and HTML_MARKUP.search(value):
        raise ValidationError({field: ["Markup and executable content are not allowed."]})
    return value


def validate_https_url(value):
    if not value:
        return ""
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValidationError("Only valid HTTPS URLs are allowed.")
    return value.strip()


def validate_application_data(value):
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise ValidationError("Application data must be a JSON object.")
    if len(str(value)) > 10000:
        raise ValidationError("Application data is too large.")
    unknown = sorted(set(value) - DEFAULT_APPLICATION_DATA_KEYS)
    if unknown:
        raise ValidationError(f"Unsupported application data keys: {', '.join(unknown)}")
    for key, item in value.items():
        if not isinstance(item, (str, int, float, bool, list, dict)) and item is not None:
            raise ValidationError(f"Invalid JSON value for {key}.")
        if isinstance(item, str) and HTML_MARKUP.search(item):
            raise ValidationError(f"Markup is not allowed in {key}.")
    return value


def validate_slug(value):
    if value and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise ValidationError("Use lowercase letters, numbers and hyphens only.")
    return value
