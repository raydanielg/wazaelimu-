import re

from django.core.exceptions import ValidationError

PERMISSION_CODE_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){2,}$")
ROLE_CODE_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def validate_permission_code_format(code):
    if not PERMISSION_CODE_RE.match(code or ""):
        raise ValidationError("Permission code must use lowercase dotted notation.")
    return code


def validate_role_code_format(code):
    if not ROLE_CODE_RE.match(code or ""):
        raise ValidationError("Role code must use lowercase snake-case notation.")
    return code
