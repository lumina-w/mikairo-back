"""Account deletion (DELETE /me) and the purge after the grace period."""

import logging
from datetime import timedelta
from typing import Any

from allauth.account.internal.flows.reauthentication import did_recently_reauthenticate
from django.conf import settings
from django.contrib.auth import get_user_model, logout
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.services.mail import send_user_email
from core import registry
from core.audit import record
from core.errors import ApiError, ErrorCode
from core.models import AuditAction

logger = logging.getLogger(__name__)


def recently_reauthenticated(request: HttpRequest) -> bool:
    """Wraps allauth's internal check, so an allauth upgrade touches one place."""
    return bool(did_recently_reauthenticate(request))


def _end_sessions(user: Any) -> None:
    from allauth.usersessions.models import UserSession

    for session in UserSession.objects.filter(user=user):
        session.end()


def request_deletion(request: HttpRequest, user: Any, confirm_email: str) -> Any:
    if not recently_reauthenticated(request):
        raise ApiError(
            401, ErrorCode.REAUTHENTICATION_REQUIRED, _("Confirm your password and try again.")
        )
    if (confirm_email or "").strip().lower() != user.email.lower():
        raise ApiError(
            400,
            ErrorCode.CONFIRMATION_MISMATCH,
            _("Type your account email to confirm."),
            errors={
                "confirm_email": [
                    {"code": "mismatch", "message": str(_("Does not match your email."))}
                ]
            },
        )
    now = timezone.now()
    with transaction.atomic():
        user.deleted_at = now
        user.purge_after = now + timedelta(days=settings.ACCOUNT_DELETION_GRACE_DAYS)
        user.is_active = False
        user.save(update_fields=["deleted_at", "purge_after", "is_active", "updated_at"])
        record(AuditAction.ACCOUNT_DELETE, user=user, request=request)
    for hook in registry.deletion_hooks():
        try:
            hook(user)
        except Exception:
            logger.exception("deletion_hook_failed", extra={"hook": hook.__name__})
    try:
        send_user_email(user, "account_deleted", {"purge_after": user.purge_after})
    except Exception:
        logger.exception("deletion_email_failed")
    _end_sessions(user)
    logout(request)
    return user


def purge_due_accounts(now: Any = None) -> int:
    """Delete every account past `purge_after`. Audit rows stay, anonymized."""
    now = now or timezone.now()
    users = get_user_model().objects.filter(purge_after__isnull=False, purge_after__lte=now)
    count = 0
    for user in users:
        for purger in registry.purgers():
            purger(user)
        with transaction.atomic():
            user.delete()
        count += 1
    if count:
        logger.info("accounts_purged", extra={"count": count})
    return count
