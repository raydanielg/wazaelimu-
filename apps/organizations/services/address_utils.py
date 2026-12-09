from django.core.exceptions import ValidationError as DjangoValidationError

from apps.organizations.exceptions import OrganizationValidationError
from apps.organizations.models import Address

ADDRESS_FIELDS = (
    "country_code",
    "region",
    "district",
    "city_or_town",
    "locality",
    "street_address",
    "postal_code",
    "latitude",
    "longitude",
    "address_type",
)


def upsert_address(value, existing=None):
    if value is None or isinstance(value, Address):
        return value
    if not isinstance(value, dict):
        raise OrganizationValidationError("Address values must be objects or null.")
    data = {field: value.get(field) for field in ADDRESS_FIELDS if field in value}
    address = existing or Address()
    for field, field_value in data.items():
        setattr(address, field, field_value)
    try:
        address.full_clean()
        address.save()
    except DjangoValidationError as exc:
        raise OrganizationValidationError(
            "Address validation failed.",
            details=getattr(exc, "message_dict", {"errors": exc.messages}),
        ) from exc
    return address


def audit_safe_value(value):
    if hasattr(value, "id"):
        return str(value.id)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value) if value is not None else ""
