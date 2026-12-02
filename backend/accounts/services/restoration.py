"""Cancelling an account deletion during its grace period (owner decision, 10-11-2026).

A sign-in with valid credentials (password or Google) on an account pending
deletion opens no session. Instead the server keeps a pending restore in the
session: the session key is rotated first (a planted session id cannot be
used later), the entry is bound to the user and to the deletion it was issued
for, it is single use and expires after `ACCOUNT_RESTORE_WINDOW_SECONDS`.
Nothing of it ever reaches the client: the session cookie is `httpOnly`.

`POST /auth/restore` consumes it (`restore_account`), `DELETE /auth/restore`
drops it (`discard_restore`). Docs: mikairo-docs `docs/api/README.md`
("Authentication") and `docs/security/security-requirements.md` (SR-16).
"""

import logging
import time
from datetime import datetime
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.audit import record
from core.errors import ApiError, ErrorCode
from core.models import AuditAction

logger = logging.getLogger(__name__)

RESTORE_SESSION_KEY = "kairo_account_restore"


def is_pending_deletion(user: Any, now: datetime | None = None) -> bool:
    """Deleted with `DELETE /me` and still inside the grace period."""
    now = now or timezone.now()
    return bool(
        not user.is_active
        and user.deleted_at is not None
        and user.purge_after is not None
        and user.purge_after > now
    )


def offer_restore(request: HttpRequest, user: Any) -> datetime:
    """Store the pending restore after the credentials were verified."""
    session = request.session
    session.cycle_key()
    session[RESTORE_SESSION_KEY] = {
        "user_id": str(user.pk),
        "deleted_at": user.deleted_at.isoformat(),
        "issued_at": time.time(),
    }
    logger.info("account_restore_offered")
    return user.purge_after


def _unavailable() -> ApiError:
    return ApiError(
        410,
        ErrorCode.ACCOUNT_RESTORE_UNAVAILABLE,
        _("The time to cancel the deletion ran out. Sign in again."),
    )


def _entry_user(entry: Any, *, for_update: bool = False) -> Any:
    """The user of a pending restore that is still valid, else None."""
    if not isinstance(entry, dict):
        return None
    issued_at = entry.get("issued_at")
    user_id = entry.get("user_id")
    if not isinstance(issued_at, int | float) or not isinstance(user_id, str):
        return None
    if time.time() - issued_at > settings.ACCOUNT_RESTORE_WINDOW_SECONDS:
        return None
    users = get_user_model().objects.all()
    if for_update:
        users = users.select_for_update()
    try:
        user = users.filter(pk=user_id).first()
    except (ValueError, ValidationError):
        return None
    if user is None or not is_pending_deletion(user) or user.deleted_at is None:
        return None
    if user.deleted_at.isoformat() != entry.get("deleted_at"):
        return None  # issued for an earlier deletion of the same account
    return user


def pending_restore(request: HttpRequest) -> Any:
    """The account of this session's pending restore (`GET /auth/restore`)."""
    user = _entry_user(request.session.get(RESTORE_SESSION_KEY))
    if user is None:
        request.session.pop(RESTORE_SESSION_KEY, None)
        raise _unavailable()
    return user


def restore_account(request: HttpRequest) -> Any:
    """Cancel the deletion, reactivate the account as it was and sign the user in.

    The calendar connection is not restored: the deletion hook revoked its
    tokens and broke the links of the linked habits (R14).
    """
    entry = request.session.pop(RESTORE_SESSION_KEY, None)  # single use, even on failure
    with transaction.atomic():
        user = _entry_user(entry, for_update=True)
        if user is None:
            raise _unavailable()
        user.is_active = True
        user.deleted_at = None
        user.purge_after = None
        user.save(update_fields=["is_active", "deleted_at", "purge_after", "updated_at"])
        record(AuditAction.ACCOUNT_RESTORE, user=user, request=request)
    from allauth.account.adapter import get_adapter

    get_adapter(request).login(request, user)  # new session key (SR-4)
    record(AuditAction.LOGIN, user=user, request=request)
    return user


def discard_restore(request: HttpRequest) -> None:
    """The user keeps the deletion: drop the pending restore (idempotent)."""
    request.session.pop(RESTORE_SESSION_KEY, None)
