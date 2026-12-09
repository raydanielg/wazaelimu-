from django.core.exceptions import ValidationError as DjangoValidationError

from apps.organizations.exceptions import OrganizationValidationError


def raise_validation_error(message, exc):
    raise OrganizationValidationError(
        message,
        details=getattr(exc, "message_dict", {"errors": exc.messages}),
    ) from exc


def full_clean_or_raise(instance, message):
    try:
        instance.full_clean()
    except DjangoValidationError as exc:
        raise_validation_error(message, exc)
