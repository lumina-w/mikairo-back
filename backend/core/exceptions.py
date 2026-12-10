"""RFC 9457 problem details for every DRF error (docs/api/README.md)."""

import logging
from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from django.utils.translation import gettext as _
from rest_framework import exceptions as drf
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from core.errors import TITLES, ApiError, ErrorCode

logger = logging.getLogger(__name__)

PROBLEM_CONTENT_TYPE = "application/problem+json"
PROBLEM_BASE_URI = "https://mikairo.co/problems/"

_STATUS_CODES = {
    400: ErrorCode.VALIDATION_ERROR,
    401: ErrorCode.AUTHENTICATION_REQUIRED,
    403: ErrorCode.PERMISSION_DENIED,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    406: ErrorCode.NOT_ACCEPTABLE,
    413: ErrorCode.PAYLOAD_TOO_LARGE,
    415: ErrorCode.UNSUPPORTED_MEDIA_TYPE,
    429: ErrorCode.RATE_LIMITED,
}


def problem_body(
    status: int,
    code: str,
    detail: Any = None,
    *,
    instance: str | None = None,
    errors: dict[str, list[dict[str, str]]] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "type": PROBLEM_BASE_URI + code,
        "title": str(TITLES.get(code, code)),
        "status": status,
        "code": code,
    }
    if detail:
        body["detail"] = str(detail)
    if instance:
        body["instance"] = instance
    if errors:
        body["errors"] = errors
    if extra:
        body.update(extra)
    return body


def problem_response(
    status: int,
    code: str,
    detail: Any = None,
    *,
    instance: str | None = None,
    errors: dict[str, list[dict[str, str]]] | None = None,
    extra: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> Response:
    body = problem_body(status, code, detail, instance=instance, errors=errors, extra=extra)
    response = Response(body, status=status, headers=headers)
    response.content_type = PROBLEM_CONTENT_TYPE
    return response


def _flatten(detail: Any, prefix: str = "") -> dict[str, list[dict[str, str]]]:
    """DRF ValidationError detail to {"field.path": [{code, message}]}."""
    out: dict[str, list[dict[str, str]]] = {}
    if isinstance(detail, dict):
        for key, value in detail.items():
            name = "non_field_errors" if key == "non_field_errors" else str(key)
            path = f"{prefix}.{name}" if prefix else name
            out.update(_flatten(value, path))
    elif isinstance(detail, list):
        if all(isinstance(item, (drf.ErrorDetail, str)) for item in detail):
            out[prefix or "non_field_errors"] = [
                {"code": getattr(item, "code", "invalid"), "message": str(item)} for item in detail
            ]
        else:
            for index, item in enumerate(detail):
                if item:
                    out.update(_flatten(item, f"{prefix}.{index}" if prefix else str(index)))
    else:
        out[prefix or "non_field_errors"] = [
            {"code": getattr(detail, "code", "invalid"), "message": str(detail)}
        ]
    return out


def problem_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    request = context.get("request")
    instance = request.path if request is not None else None

    if isinstance(exc, ApiError):
        return problem_response(
            exc.status,
            exc.code,
            exc.detail,
            instance=instance,
            errors=exc.errors,
            extra=exc.extra,
            headers=exc.headers,
        )

    if isinstance(exc, Http404):
        exc = drf.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = drf.PermissionDenied()

    if isinstance(exc, drf.ValidationError):
        return problem_response(
            400,
            ErrorCode.VALIDATION_ERROR,
            _("One or more fields are invalid."),
            instance=instance,
            errors=_flatten(exc.detail),
        )

    if isinstance(exc, drf.APIException):
        response = drf_exception_handler(exc, context)
        status = exc.status_code
        code = _STATUS_CODES.get(status, ErrorCode.SERVER_ERROR)
        headers = {}
        if response is not None:
            for header in ("Retry-After", "WWW-Authenticate", "Allow"):
                if header in response:
                    headers[header] = response[header]
        detail = None if isinstance(exc, (drf.NotFound, drf.NotAuthenticated)) else exc.detail
        if isinstance(exc, drf.ParseError):
            return problem_response(
                400,
                ErrorCode.VALIDATION_ERROR,
                _("Malformed request body."),
                instance=instance,
                errors={"non_field_errors": [{"code": "parse_error", "message": str(exc.detail)}]},
            )
        return problem_response(status, code, detail, instance=instance, headers=headers)

    logger.exception("unhandled_api_error", extra={"path": instance})
    return problem_response(500, ErrorCode.SERVER_ERROR, instance=instance)
