import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import JsonResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from apps.common.exceptions import DomainError

logger = logging.getLogger(__name__)


def correlation_id_for(request):
    return getattr(request, "correlation_id", None) if request is not None else None


def success_response(
    data=None,
    *,
    message="Request completed successfully.",
    status_code=status.HTTP_200_OK,
    request=None,
    meta=None,
):
    response_meta = {"correlation_id": correlation_id_for(request)}
    if meta:
        response_meta.update(meta)
    return Response(
        {"success": True, "message": message, "data": data, "meta": response_meta},
        status=status_code,
    )


def error_payload(code, message, *, details=None, correlation_id=None):
    return {
        "success": False,
        "error": {"code": code, "message": message, "details": details or {}},
        "meta": {"correlation_id": correlation_id},
    }


def error_response(
    code, message, *, status_code=status.HTTP_400_BAD_REQUEST, details=None, request=None
):
    return JsonResponse(
        error_payload(code, message, details=details, correlation_id=correlation_id_for(request)),
        status=status_code,
    )


def core_exception_handler(exc, context):
    request = context.get("request")
    if isinstance(exc, DomainError):
        return Response(
            error_payload(
                exc.code,
                exc.message,
                details=exc.details,
                correlation_id=correlation_id_for(request),
            ),
            status=exc.status_code,
        )

    if isinstance(exc, DjangoValidationError):
        details = exc.message_dict if hasattr(exc, "message_dict") else {"errors": exc.messages}
        return Response(
            error_payload(
                "VALIDATION_ERROR",
                "Validation failed.",
                details=details,
                correlation_id=correlation_id_for(request),
            ),
            status=status.HTTP_400_BAD_REQUEST,
        )
    if isinstance(exc, DjangoPermissionDenied):
        return Response(
            error_payload(
                "PERMISSION_DENIED",
                "Permission denied.",
                correlation_id=correlation_id_for(request),
            ),
            status=status.HTTP_403_FORBIDDEN,
        )

    response = exception_handler(exc, context)
    if response is None:
        logger.exception(
            "Unhandled API error", extra={"correlation_id": correlation_id_for(request)}
        )
        return Response(
            error_payload(
                "INTERNAL_SERVER_ERROR",
                "An unexpected internal error occurred.",
                correlation_id=correlation_id_for(request),
            ),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    detail = response.data
    message = "Request failed."
    details = {}
    if isinstance(detail, dict):
        if "detail" in detail:
            message = str(detail["detail"])
            details = {key: value for key, value in detail.items() if key != "detail"}
        else:
            message = "Validation failed."
            details = detail
    elif isinstance(detail, list):
        message = "Validation failed."
        details = {"errors": detail}

    code = getattr(exc, "default_code", "API_ERROR")
    if isinstance(code, str):
        code = code.upper().replace("-", "_").replace(" ", "_")
    else:
        code = "API_ERROR"

    response.data = error_payload(
        code, message, details=details, correlation_id=correlation_id_for(request)
    )
    return response
