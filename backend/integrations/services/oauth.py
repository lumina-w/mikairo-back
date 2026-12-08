"""Google Calendar connection: OAuth with state and PKCE, token storage, revoke."""

import base64
import hashlib
import logging
import secrets
import time
from datetime import timedelta
from typing import Any

from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core import crypto
from core.audit import record
from core.errors import ApiError, ErrorCode
from core.models import AuditAction
from integrations.models import CalendarConnection, CalendarSource, CalendarStatus
from integrations.providers import get_provider
from integrations.providers.google import SCOPE, ProviderError
from integrations.services.links import break_links

logger = logging.getLogger(__name__)
STATE_KEY = "calendar_oauth"
STATE_TTL = 600


def start_connect(request: HttpRequest) -> str:
    user: Any = request.user
    if CalendarConnection.objects.filter(user=user, status=CalendarStatus.ACTIVE).exists():
        raise ApiError(
            409, ErrorCode.CALENDAR_ALREADY_CONNECTED, _("A calendar is already connected.")
        )
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    request.session[STATE_KEY] = {"state": state, "verifier": verifier, "at": int(time.time())}
    return get_provider().authorization_url(state, challenge)


def _pop_state(request: HttpRequest, state: str) -> str | None:
    stored = request.session.pop(STATE_KEY, None)
    if not stored or not secrets.compare_digest(str(stored.get("state", "")), state or ""):
        return None
    if int(time.time()) - int(stored.get("at", 0)) > STATE_TTL:
        return None
    return str(stored["verifier"])


def complete_callback(
    request: HttpRequest, code: str | None, state: str | None, error: str | None
) -> str:
    """Returns a result code for the redirect: connected or an error code."""
    user: Any = request.user
    verifier = _pop_state(request, state or "")
    if verifier is None:
        return "invalid_state"
    if error or not code:
        return "access_denied"
    provider = get_provider()
    try:
        tokens = provider.exchange_code(code, verifier)
        if SCOPE not in tokens.scopes or any("calendar" in s and s != SCOPE for s in tokens.scopes):
            provider.revoke(tokens.access_token)
            return "invalid_scope"
        calendars = provider.list_calendars(tokens.access_token)
    except ProviderError as exc:
        logger.warning("calendar_connect_failed", extra={"code": exc.code})
        return exc.code
    primary = next((c for c in calendars if c["primary"]), None)
    with transaction.atomic():
        CalendarConnection.objects.filter(user=user).delete()
        connection = CalendarConnection.objects.create(
            user=user,
            account_email=primary["id"] if primary and "@" in primary["id"] else "",
            access_token=crypto.encrypt(tokens.access_token),
            refresh_token=crypto.encrypt(tokens.refresh_token) if tokens.refresh_token else "",
            token_expires_at=tokens.expires_at,
            scopes=tokens.scopes,
        )
        for calendar in calendars:
            CalendarSource.objects.create(
                user=user,
                connection=connection,
                external_id=calendar["id"],
                name=calendar["name"],
                color=calendar["color"],
                is_primary=calendar["primary"],
                included=calendar["primary"],
            )
        record(AuditAction.CALENDAR_CONNECT, user=user, request=request)
    from integrations.tasks import sync_calendar_connection

    transaction.on_commit(lambda: sync_calendar_connection.delay(str(connection.id)))
    return "connected"


def access_token(connection: CalendarConnection) -> str:
    """A valid access token, refreshed server-side when it is about to expire."""
    if connection.token_expires_at and connection.token_expires_at > timezone.now() + timedelta(
        minutes=2
    ):
        return crypto.decrypt(connection.access_token)
    if not connection.refresh_token:
        raise ProviderError("invalid_grant")
    tokens = get_provider().refresh(crypto.decrypt(connection.refresh_token))
    connection.access_token = crypto.encrypt(tokens.access_token)
    if tokens.refresh_token:
        connection.refresh_token = crypto.encrypt(tokens.refresh_token)
    connection.token_expires_at = tokens.expires_at
    connection.save(
        update_fields=["access_token", "refresh_token", "token_expires_at", "updated_at"]
    )
    return tokens.access_token


def _revoke(connection: CalendarConnection) -> None:
    try:
        token = crypto.decrypt(connection.refresh_token or connection.access_token)
        get_provider().revoke(token)
    except Exception:  # best effort: the connection is deleted anyway
        logger.warning("calendar_revoke_failed")


def disconnect(user: Any, request: HttpRequest | None = None) -> bool:
    connection = CalendarConnection.objects.filter(user=user).first()
    if connection is None:
        return False
    _revoke(connection)
    from integrations.models import CalendarEventSeries

    series_ids = list(
        CalendarEventSeries.objects.filter(source__connection=connection).values_list(
            "id", flat=True
        )
    )
    with transaction.atomic():
        connection.delete()
        break_links(user, series_ids)
        record(AuditAction.CALENDAR_DISCONNECT, user=user, request=request)
    return True


def revoke_for_user(user: Any) -> None:
    """Purge hook: revoke and drop the connection."""
    for connection in CalendarConnection.objects.filter(user=user):
        _revoke(connection)
        connection.delete()


def end_connection_on_deletion(user: Any) -> None:
    """Account deletion hook: revoke the tokens at once and break the links (R14).

    The habits keep `link_type = calendar` and their history, so an account
    whose deletion is cancelled shows the broken link state until the user
    connects Google Calendar again.
    """
    from integrations.models import CalendarEventSeries

    for connection in CalendarConnection.objects.filter(user=user):
        _revoke(connection)
        series_ids = list(
            CalendarEventSeries.objects.filter(source__connection=connection).values_list(
                "id", flat=True
            )
        )
        with transaction.atomic():
            connection.delete()
            break_links(user, series_ids)


def rotate_tokens() -> int:
    count = 0
    for connection in CalendarConnection.objects.all():
        connection.access_token = crypto.rotate(connection.access_token)
        if connection.refresh_token:
            connection.refresh_token = crypto.rotate(connection.refresh_token)
        connection.save(update_fields=["access_token", "refresh_token", "updated_at"])
        count += 1
    return count
