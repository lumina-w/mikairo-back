from django.http import HttpRequest
from rest_framework import authentication, exceptions
from rest_framework.request import Request


class SessionAuthentication(authentication.SessionAuthentication):
    """Django session (set by django-allauth headless) with CSRF on unsafe methods.

    Returns a `WWW-Authenticate` value so DRF answers 401, not 403, without a
    session (docs/api/README.md).
    """

    def authenticate_header(self, request: Request) -> str:
        return 'Session realm="api"'


def enforce_csrf(request: HttpRequest) -> None:
    """CSRF check for a public view: DRF only runs it for authenticated sessions.

    Takes the Django request, so the check never parses the body with the DRF
    parsers (SR-5).
    """
    check = authentication.CSRFCheck(lambda _request: None)  # type: ignore[arg-type]
    check.process_request(request)
    reason = check.process_view(request, None, (), {})  # type: ignore[arg-type]
    if reason:
        raise exceptions.PermissionDenied(f"CSRF Failed: {reason}")
