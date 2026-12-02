"""RFC 9457 problems of the internal commercial API.

Codes are the closed catalogue of the internal contract (`Problem.code` in
`contract/internal-commercial/v1/openapi.yaml`), not the public `ErrorCode`.
"""

from typing import Any

from django.http import Http404
from rest_framework import exceptions as drf
from rest_framework.response import Response

PROBLEM_CONTENT_TYPE = "application/problem+json"
PROBLEM_BASE_URI = "urn:lumina-w:internal-commercial:problem:"

TITLES = {
    "unauthenticated": "Unauthenticated",
    "token_expired": "Token expired",  # nosec B105 - problem title
    "invalid_audience": "Invalid audience",
    "unknown_key": "Unknown key",
    "replayed_token": "Replayed token",  # nosec B105 - problem title
    "insufficient_scope": "Insufficient scope",
    "invalid_parameter": "Invalid parameter",
    "invalid_cursor": "Invalid cursor",
    "range_too_large": "Range too large",
    "not_found": "Not found",
    "method_not_allowed": "Method not allowed",
    "capability_not_supported": "Capability not supported",
    "cursor_expired": "Cursor expired",
    "rate_limited": "Rate limited",
    "unavailable": "Unavailable",
    "internal_error": "Internal error",
}


class InternalProblem(drf.APIException):
    def __init__(
        self, status: int, code: str, detail: str = "", headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(detail or TITLES[code])
        self.status_code = status
        self.problem_code = code
        self.headers = headers or {}


def problem(status: int, code: str, detail: str = "", headers: Any = None) -> Response:
    body = {
        "type": PROBLEM_BASE_URI + code,
        "title": TITLES[code],
        "status": status,
        "code": code,
    }
    if detail:
        body["detail"] = detail
    response = Response(body, status=status, headers=headers)
    response.content_type = PROBLEM_CONTENT_TYPE
    return response


def internal_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Every error of the namespace, including unexpected ones, as a problem."""
    if isinstance(exc, InternalProblem):
        return problem(exc.status_code, exc.problem_code, str(exc.detail), exc.headers)
    if isinstance(exc, Http404 | drf.NotFound):
        return problem(404, "not_found")
    if isinstance(exc, drf.Throttled):
        wait = int(getattr(exc, "wait", None) or 1)
        return problem(429, "rate_limited", headers={"Retry-After": str(wait)})
    if isinstance(exc, drf.MethodNotAllowed):
        return problem(405, "method_not_allowed", "Only GET and HEAD are allowed.")
    if isinstance(exc, drf.NotAuthenticated | drf.AuthenticationFailed):
        return problem(401, "unauthenticated")
    if isinstance(exc, drf.PermissionDenied):
        return problem(403, "insufficient_scope")
    if isinstance(exc, drf.APIException):
        return problem(exc.status_code, "invalid_parameter", str(exc.detail))
    raise exc
