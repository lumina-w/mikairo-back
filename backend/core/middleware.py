from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.utils import translation


class UserLocaleMiddleware:
    """Authenticated requests use the account locale; anonymous ones Accept-Language."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        user = getattr(request, "user", None)
        locale = (
            getattr(user, "locale", None) if user is not None and user.is_authenticated else None
        )
        if locale:
            translation.activate(locale)
            request.LANGUAGE_CODE = locale
        response = self.get_response(request)
        if locale:
            response.headers.setdefault("Content-Language", locale)
        return response


class SecurityHeadersMiddleware:
    """`Cache-Control: no-store` on authenticated API responses; CSP on the admin."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response
        self.admin_prefix = "/" + settings.ADMIN_URL_PATH

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if request.path.startswith("/api/"):
            user = getattr(request, "user", None)
            if user is not None and user.is_authenticated:
                response.headers["Cache-Control"] = "no-store"
        elif request.path.startswith(self.admin_prefix):
            response.headers.setdefault("Content-Security-Policy", settings.ADMIN_CSP)
        return response
