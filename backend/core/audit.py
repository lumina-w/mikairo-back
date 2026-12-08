"""Audit trail (SR-13): actor, action, time, HMAC of IP and user agent."""

import hashlib
import hmac
import logging
from typing import Any

from django.conf import settings
from django.http import HttpRequest

from core.models import AuditAction, AuditLog

logger = logging.getLogger(__name__)


def _hmac(value: str) -> str:
    if not value:
        return ""
    return hmac.new(settings.AUDIT_HASH_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def user_ref(user_id: Any) -> str:
    return _hmac(str(user_id)) if user_id else ""


def client_ip(request: HttpRequest | None) -> str:
    if request is None:
        return ""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        # The proxy appends the real client address last.
        return forwarded.split(",")[-1].strip()
    return str(request.META.get("REMOTE_ADDR", ""))


def record(
    action: AuditAction | str, *, user: Any = None, request: HttpRequest | None = None
) -> None:
    """Write one audit row. Failures are logged and never break the request."""
    try:
        user_id = getattr(user, "pk", None)
        AuditLog.objects.create(
            user_id=user_id,
            user_ref=user_ref(user_id),
            action=str(action),
            ip_hash=_hmac(client_ip(request)),
            user_agent_hash=_hmac(request.META.get("HTTP_USER_AGENT", "") if request else ""),
        )
    except Exception:
        logger.exception("audit_write_failed", extra={"action": str(action)})
