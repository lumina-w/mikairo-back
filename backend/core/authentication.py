from rest_framework import authentication
from rest_framework.request import Request


class SessionAuthentication(authentication.SessionAuthentication):
    """Django session (set by django-allauth headless) with CSRF on unsafe methods.

    Returns a `WWW-Authenticate` value so DRF answers 401, not 403, without a
    session (docs/api/README.md).
    """

    def authenticate_header(self, request: Request) -> str:
        return 'Session realm="api"'
