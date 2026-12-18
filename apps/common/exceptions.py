"""Standardized global exception handling for contract-compliant error payloads."""

import logging
from datetime import datetime, timezone

from django.core.exceptions import PermissionDenied, ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("apps.exceptions")


class LibraryAPIException(exceptions.APIException):
    """Base structured exception with explicit machine-readable error code."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "A library domain error occurred."
    default_code = "LIBRARY_ERROR"

    def __init__(self, detail=None, code=None, status_code=None, extra_details=None):
        if status_code is not None:
            self.status_code = status_code
        self.error_code = code or self.default_code
        self.extra_details = extra_details
        super().__init__(detail=detail or self.default_detail, code=self.error_code)


class ConflictError(LibraryAPIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "The request conflicts with the current resource state."
    default_code = "CONFLICT"


class BusinessRuleError(LibraryAPIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Business rule validation failed."
    default_code = "BUSINESS_RULE_VIOLATION"


class ExternalServiceError(LibraryAPIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = "An upstream external service failed or timed out."
    default_code = "EXTERNAL_SERVICE_ERROR"


class ResourceNotFoundError(LibraryAPIException):
    status_code = status.HTTP_404_NOT_FOUND
    default_detail = "The requested resource was not found."
    default_code = "NOT_FOUND"


STATUS_CODE_MAP = {
    400: "VALIDATION_ERROR",
    401: "AUTHENTICATION_REQUIRED",
    403: "PERMISSION_DENIED",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    415: "UNSUPPORTED_MEDIA_TYPE",
    422: "UNPROCESSABLE_ENTITY",
    429: "RATE_LIMIT_EXCEEDED",
    500: "INTERNAL_SERVER_ERROR",
    502: "EXTERNAL_SERVICE_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


def _extract_message(data, default_message: str) -> str:
    if isinstance(data, dict):
        if "detail" in data:
            return str(data["detail"])
        if "non_field_errors" in data and data["non_field_errors"]:
            first = data["non_field_errors"][0]
            return str(first)
        for key, value in data.items():
            if isinstance(value, list) and value:
                return f"{key}: {value[0]}"
            if isinstance(value, str):
                return f"{key}: {value}"
    elif isinstance(data, list) and data:
        return str(data[0])
    elif isinstance(data, str):
        return data
    return default_message


def custom_exception_handler(exc, context):
    """Formats every API error into the cross-framework standardized error envelope."""
    request = context.get("request")
    request_id = getattr(request, "request_id", None) if request is not None else None
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
        exc = exceptions.ValidationError(detail=detail)
    elif isinstance(exc, Http404):
        exc = exceptions.NotFound(detail=str(exc) or "Resource not found.")
    elif isinstance(exc, PermissionDenied):
        exc = exceptions.PermissionDenied(detail=str(exc) or "You do not have permission to perform this action.")

    response = drf_exception_handler(exc, context)

    if response is None:
        logger.exception("Unhandled API exception", extra={"request_id": request_id})
        return Response(
            {
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "An unexpected internal server error occurred.",
                    "details": None,
                    "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
                    "request_id": request_id,
                    "timestamp": timestamp,
                }
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    status_code = response.status_code
    if isinstance(exc, LibraryAPIException):
        error_code = exc.error_code
        message = str(exc.detail)
        details = exc.extra_details
    else:
        error_code = STATUS_CODE_MAP.get(status_code, "API_ERROR")
        if hasattr(exc, "default_code") and status_code not in STATUS_CODE_MAP:
            error_code = str(exc.default_code).upper()
        message = _extract_message(response.data, "Request failed.")
        details = response.data if isinstance(response.data, (dict, list)) and "detail" not in response.data else None

    response.data = {
        "error": {
            "code": error_code,
            "message": message,
            "details": details,
            "status_code": status_code,
            "request_id": request_id,
            "timestamp": timestamp,
        }
    }
    return response
