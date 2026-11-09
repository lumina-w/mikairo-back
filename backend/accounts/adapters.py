"""django-allauth adapters: subject prefix, email locale, progressive lockout."""

from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.http import HttpRequest
from django.utils import translation
from django.utils.encoding import force_str

LOCKOUT_THRESHOLD = 5
LOCKOUT_BASE_SECONDS = 60
LOCKOUT_MAX_SECONDS = 60 * 60


def _lock_keys(email: str) -> tuple[str, str]:
    email = (email or "").strip().lower()
    return f"login-fail:{email}", f"login-lock:{email}"


class AccountAdapter(DefaultAccountAdapter):
    def format_email_subject(self, subject: str) -> str:
        return f"[{settings.APP_NAME}] {force_str(subject)}"

    def send_mail(self, template_prefix: str, email: str, context: dict) -> None:
        """Render account emails in the user's locale when the account exists."""
        user = get_user_model().objects.filter(email__iexact=email).only("locale").first()
        locale = (
            getattr(user, "locale", None) or translation.get_language() or settings.LANGUAGE_CODE
        )
        site = SimpleNamespace(name=settings.APP_NAME, domain=urlsplit(settings.APP_URL).netloc)
        context = {
            **context,
            "current_site": site,
            "app_name": settings.APP_NAME,
            "app_url": settings.APP_URL,
        }
        with translation.override(locale):
            super().send_mail(template_prefix, email, context)

    # Progressive lockout on top of allauth's `login_failed` rate limit: every
    # LOCKOUT_THRESHOLD failures for one email lock it for a duration that
    # doubles each time, up to one hour (docs/security/security-requirements.md).
    def pre_authenticate(self, request: HttpRequest, **credentials: Any) -> None:
        _fail_key, lock_key = _lock_keys(credentials.get("email", ""))
        if cache.get(lock_key):
            raise self.validation_error("too_many_login_attempts")
        super().pre_authenticate(request, **credentials)

    def authentication_failed(self, request: HttpRequest, **credentials: Any) -> None:
        fail_key, lock_key = _lock_keys(credentials.get("email", ""))
        failures = cache.get(fail_key, 0) + 1
        cache.set(fail_key, failures, LOCKOUT_MAX_SECONDS * 24)
        if failures % LOCKOUT_THRESHOLD == 0:
            step = failures // LOCKOUT_THRESHOLD - 1
            cache.set(lock_key, True, min(LOCKOUT_BASE_SECONDS * 2**step, LOCKOUT_MAX_SECONDS))
        from core.audit import record
        from core.models import AuditAction

        record(AuditAction.FAILED_LOGIN, request=request)

    def login(self, request: HttpRequest, user: Any) -> None:
        fail_key, lock_key = _lock_keys(getattr(user, "email", ""))
        cache.delete_many([fail_key, lock_key])
        super().login(request, user)


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    """Google login: only a verified Google email may connect to an existing account.

    allauth already enforces it (SOCIALACCOUNT_EMAIL_AUTHENTICATION uses the
    provider's verified flag); this adapter is the place for future rules.
    """
