"""Read queries of the internal commercial API, in the contract's shapes.

The only cross-user reads of the API (mikairo-docs ADR 0015). They return
allowlisted dicts built by `account_snapshot`, never model instances.
"""

import base64
import binascii
import json
import uuid
from datetime import date, datetime
from typing import Any

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils.dateparse import parse_datetime

from ..models import ActivityDaily, CommercialEvent, CommercialTombstone
from ..problems import InternalProblem
from ..services.outbox import committed_watermark
from .accounts import ACTIVE, DELETED, SUSPENDED, account_snapshot, iso

MAX_ACTIVITY_DAYS = 92


def _invalid(code: str, detail: str) -> InternalProblem:
    return InternalProblem(400, code, detail)


def _encode(values: list[str]) -> str:
    return base64.urlsafe_b64encode(json.dumps(values).encode()).decode().rstrip("=")


def _decode(cursor: str) -> list[str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        values = json.loads(base64.urlsafe_b64decode(padded.encode()))
    except (ValueError, binascii.Error) as exc:
        raise _invalid("invalid_cursor", "Unreadable cursor.") from exc
    if not (
        isinstance(values, list) and len(values) == 2 and all(isinstance(v, str) for v in values)
    ):
        raise _invalid("invalid_cursor", "Unreadable cursor.")
    return values


def tombstone_snapshot(tombstone: CommercialTombstone) -> dict[str, Any]:
    erased = iso(tombstone.erased_at)
    return {
        "id": str(tombstone.account_id),
        "account_type": "individual",
        "status": DELETED,
        "created_at": iso(tombstone.account_created_at) or erased,
        "updated_at": erased,
        "deleted_at": erased,
        "erased": True,
        "country": None,
        "members_count": 0,
        "current_plan_code": None,
        "current_subscription_status": "free",
        "acquisition": None,
        "contact": None,
        "display_name": None,
    }


def account_detail(account_id: str) -> dict[str, Any] | None:
    try:
        pk = uuid.UUID(account_id)
    except ValueError:
        return None
    user = get_user_model().objects.filter(pk=pk).first()
    if user is not None:
        return account_snapshot(user)
    tombstone = CommercialTombstone.objects.filter(account_id=pk).first()
    return tombstone_snapshot(tombstone) if tombstone else None


def account_page(
    *,
    limit: int,
    cursor: str | None,
    updated_since: datetime | None,
    status: str | None,
    include_deleted: bool,
) -> tuple[list[dict[str, Any]], str | None, bool]:
    """Live accounts ordered by (updated_at, id). Erased ones only via detail and events."""
    users = get_user_model().objects.all()
    if status == ACTIVE:
        users = users.filter(is_active=True, deleted_at__isnull=True)
    elif status == SUSPENDED:
        users = users.filter(is_active=False, deleted_at__isnull=True)
    elif status == DELETED:
        users = users.filter(deleted_at__isnull=False)
    elif not include_deleted:
        users = users.filter(deleted_at__isnull=True)
    if updated_since is not None:
        users = users.filter(updated_at__gte=updated_since)
    if cursor:
        after_at, after_id = _decode(cursor)
        moment = parse_datetime(after_at)
        if moment is None:
            raise _invalid("invalid_cursor", "Unreadable cursor.")
        users = users.filter(Q(updated_at__gt=moment) | Q(updated_at=moment, id__gt=after_id))
    rows = list(users.order_by("updated_at", "id")[: limit + 1])
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = _encode([rows[-1].updated_at.isoformat(), str(rows[-1].pk)]) if rows else None
    return [account_snapshot(u) for u in rows], next_cursor, has_more


def event_dict(event: CommercialEvent) -> dict[str, Any]:
    return {
        "event_id": str(event.id),
        "sequence": str(event.sequence),
        "type": event.type,
        "occurred_at": iso(event.occurred_at),
        "account_id": str(event.account_id),
        "subject_id": None,
        "data": event.data,
    }


def event_page(
    *, limit: int, after: str | None, types: list[str] | None
) -> tuple[list[dict[str, Any]], str, bool]:
    """Events after the cursor and up to the committed watermark (IPI-DATA-04a).

    A cursor is always the sequence of an event the API returned, so if that
    event no longer exists it was pruned: the consumer must reconcile (410).
    """
    start = 0
    if after:
        if not after.isdigit():
            raise _invalid("invalid_cursor", "The cursor is a sequence number.")
        start = int(after)
        if start and not CommercialEvent.objects.filter(sequence=start).exists():
            raise InternalProblem(410, "cursor_expired", "Run a full reconciliation.")
    watermark = committed_watermark()
    events = CommercialEvent.objects.filter(sequence__gt=start, sequence__lte=watermark)
    if types:
        events = events.filter(type__in=types)
    rows = list(events.order_by("sequence")[: limit + 1])
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = str(rows[-1].sequence) if rows else str(start)
    return [event_dict(e) for e in rows], next_cursor, has_more


def activity_rows(start: date, end: date) -> list[dict[str, Any]]:
    if end < start:
        raise _invalid("invalid_parameter", "`to` is before `from`.")
    if (end - start).days + 1 > MAX_ACTIVITY_DAYS:
        raise _invalid("range_too_large", f"At most {MAX_ACTIVITY_DAYS} days.")
    return [
        {
            "date": row.date.isoformat(),
            "registered_users": row.registered_users,
            "new_users": row.new_users,
            "active_users_1d": row.active_users_1d,
            "active_users_7d": row.active_users_7d,
            "active_users_30d": row.active_users_30d,
            "active_accounts_30d": row.active_accounts_30d,
            "features": row.features,
        }
        for row in ActivityDaily.objects.filter(date__gte=start, date__lte=end)
    ]
