"""Offline sync (R13, docs/architecture/offline-sync.md)."""

import base64
import binascii
import logging
from datetime import datetime, timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import BooleanField, ExpressionWrapper, Value
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from core.errors import ApiError, ErrorCode
from core.models import SyncTombstone, committed_change_seq, lock_change_seq, next_change_seq
from tracking.models import HabitLog
from tracking.services.logs import clamp_updated_at, create_log, delete_log, update_log

logger = logging.getLogger(__name__)

APPLIED, DUPLICATE, CONFLICT, REJECTED = "applied", "duplicate", "conflict", "rejected"


# ------------------------------------------------------------------ tombstones


def record_tombstone(user_id: Any, entity: str, object_id: Any) -> None:
    if user_id is None:
        return
    SyncTombstone.objects.create(
        user_id=user_id, entity=entity, object_id=object_id, change_seq=next_change_seq()
    )


def purge_tombstones() -> int:
    """Daily cleaner: soft-deleted logs and sessions and tombstones past retention."""
    from focus.models import FocusSession

    limit = timezone.now() - timedelta(days=settings.TOMBSTONE_RETENTION_DAYS)
    total = SyncTombstone.objects.filter(deleted_at__lt=limit).delete()[0]
    total += HabitLog.objects.filter(is_deleted=True, updated_at__lt=limit).delete()[0]
    total += FocusSession.objects.filter(is_deleted=True, updated_at__lt=limit).delete()[0]
    return total


# ---------------------------------------------------------------------- cursor


def encode_cursor(seq: int, issued: datetime | None = None) -> str:
    issued = issued or timezone.now()
    raw = f"v1:{seq}:{int(issued.timestamp())}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> int:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        version, seq, issued = base64.urlsafe_b64decode(padded).decode().split(":")
        if version != "v1":
            raise ValueError(version)
        value, stamp = int(seq), int(issued)
    except (ValueError, UnicodeDecodeError, binascii.Error) as exc:
        raise ApiError(400, ErrorCode.INVALID_CURSOR, _("The cursor is not valid.")) from exc
    age = timezone.now().timestamp() - stamp
    if age > settings.TOMBSTONE_RETENTION_DAYS * 86400:
        raise ApiError(
            410, "sync_cursor_expired", _("The cursor expired. Pull again without a cursor.")
        )
    return value


# ------------------------------------------------------------------------ push


def _errors_of(exc: Any) -> dict[str, Any] | None:
    if isinstance(exc, ApiError):
        return exc.errors
    return None


def _rejected(index: int, entity: str, item_id: Any, exc: Any) -> dict[str, Any]:
    errors: dict[str, Any] | None
    if isinstance(exc, serializers.ValidationError):
        detail: Any = exc.detail
        errors = {
            k: [{"code": getattr(m, "code", "invalid"), "message": str(m)} for m in v]
            for k, v in (detail.items() if isinstance(detail, dict) else [])
        }
        code: str = ErrorCode.VALIDATION_ERROR
    else:
        code, errors = exc.code, _errors_of(exc)
    return {
        "index": index,
        "entity": entity,
        "id": item_id,
        "status": REJECTED,
        "code": code,
        "errors": errors or None,
        "clock_skew": False,
        "server_version": None,
    }


def _result(index: int, entity: str, row: Any, status: str, skew: bool) -> dict[str, Any]:
    return {
        "index": index,
        "entity": entity,
        "id": row.id,
        "status": status,
        "code": None,
        "errors": None,
        "clock_skew": skew,
        "server_version": row,
    }


def _owned(model: Any, user: Any, item_id: Any) -> Any:
    row = model.objects.select_for_update().filter(id=item_id).first()
    if row is not None and row.user_id != user.id:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return row


def _push_log(user: Any, op: str, data: dict[str, Any]) -> tuple[Any, str, bool]:
    from tracking.serializers import HabitLogCreateSerializer
    from tracking.view_serializers import SyncDeleteSerializer

    payload: Any = (SyncDeleteSerializer if op == "delete" else HabitLogCreateSerializer)(data=data)
    payload.is_valid(raise_exception=True)
    values = dict(payload.validated_data)
    updated_at, skew = clamp_updated_at(values["updated_at"])
    existing = _owned(HabitLog, user, values["id"])
    if existing is None:
        if op == "delete":
            raise ApiError(404, ErrorCode.NOT_FOUND)
        values["updated_at"] = updated_at
        log, _created = create_log(user, values)
        return log, APPLIED, skew
    if updated_at == existing.updated_at:
        return existing, DUPLICATE, skew
    if updated_at < existing.updated_at:
        return existing, CONFLICT, skew
    if op == "delete":
        delete_log(existing, updated_at)
    else:
        if values["habit"] != existing.habit_id:
            raise ApiError(
                400,
                ErrorCode.VALIDATION_ERROR,
                _("One or more fields are invalid."),
                errors={"habit": [{"code": "immutable", "message": str(_("Cannot change."))}]},
            )
        update_log(existing, values, updated_at)
    existing.refresh_from_db()
    return existing, APPLIED, skew


def _push_session(user: Any, op: str, data: dict[str, Any]) -> tuple[Any, str, bool]:
    from focus.models import FocusSession
    from focus.serializers import FocusSessionSyncSerializer
    from focus.services.sessions import delete_session, sync_session
    from tracking.view_serializers import SyncDeleteSerializer

    serializer: Any = SyncDeleteSerializer if op == "delete" else FocusSessionSyncSerializer
    payload = serializer(data=data)
    payload.is_valid(raise_exception=True)
    values = dict(payload.validated_data)
    updated_at, skew = clamp_updated_at(values["updated_at"])
    existing = _owned(FocusSession, user, values["id"])
    if existing is not None:
        if updated_at == existing.updated_at:
            return existing, DUPLICATE, skew
        if updated_at < existing.updated_at:
            return existing, CONFLICT, skew
    if op == "delete":
        if existing is None:
            raise ApiError(404, ErrorCode.NOT_FOUND)
        delete_session(existing, updated_at)
        existing.refresh_from_db()
        return existing, APPLIED, skew
    return sync_session(user, values, existing, updated_at), APPLIED, skew


PUSHERS = {"habit_log": _push_log, "focus_session": _push_session}


def push(user: Any, operations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Apply each operation in order, each in its own transaction (R13)."""
    results = []
    for index, operation in enumerate(operations):
        entity, op, data = operation["entity"], operation["op"], operation["data"]
        item_id = data.get("id") if isinstance(data, dict) else None
        try:
            with transaction.atomic():
                lock_change_seq()  # before the row lock in _owned (ADR 0013)
                row, status, skew = PUSHERS[entity](user, op, data)
            results.append(_result(index, entity, row, status, skew))
        except (ApiError, serializers.ValidationError) as exc:
            results.append(_rejected(index, entity, item_id, exc))
    return results


# ------------------------------------------------------------------------ pull


def _sources(user: Any) -> list[tuple[str, Any, Any, Any]]:
    """(entity, queryset, tombstone filter, serializer class) for every pulled table."""
    from django.db.models import Q

    from categories.models import Category
    from categories.serializers import CategorySerializer
    from focus.models import FocusPreset, FocusSession
    from focus.serializers import FocusPresetSerializer, FocusSessionSerializer
    from habits.models import Habit, Reminder
    from habits.serializers import HabitSerializer, ReminderSerializer
    from notifications.models import Notification
    from notifications.serializers import MilestoneSerializer, NotificationSerializer
    from tracking.models import Milestone, PeriodResult
    from tracking.serializers import HabitLogSerializer, PeriodResultSerializer

    deleted_at = Q(deleted_at__isnull=False)
    tombstone = Q(is_deleted=True)
    return [
        ("category", Category.objects.filter(user=user), deleted_at, CategorySerializer),
        ("habit", Habit.objects.filter(user=user), deleted_at, HabitSerializer),
        ("reminder", Reminder.objects.filter(user=user), None, ReminderSerializer),
        ("habit_log", HabitLog.objects.filter(user=user), tombstone, HabitLogSerializer),
        (
            "focus_session",
            FocusSession.objects.filter(user=user),
            tombstone,
            FocusSessionSerializer,
        ),
        (
            "focus_preset",
            FocusPreset.objects.filter(Q(user=user) | Q(user__isnull=True)),
            None,
            FocusPresetSerializer,
        ),
        (
            "period_result",
            PeriodResult.objects.filter(user=user).select_related("config_version", "user"),
            None,
            PeriodResultSerializer,
        ),
        (
            "milestone",
            Milestone.objects.filter(user=user).select_related("habit"),
            None,
            MilestoneSerializer,
        ),
        ("notification", Notification.objects.filter(user=user), None, NotificationSerializer),
    ]


def pull(user: Any, cursor: str | None, limit: int) -> dict[str, Any]:
    snapshot = cursor is None
    after = -1 if snapshot else decode_cursor(cursor)  # type: ignore[arg-type]
    # ADR 0013: every change_seq up to the watermark is committed, nothing
    # above it is returned, so a slow writer that commits later is not skipped.
    watermark = committed_change_seq()
    changes: list[dict[str, Any]] = []
    for entity, queryset, deleted_q, serializer in _sources(user):
        rows = queryset.filter(change_seq__gt=after, change_seq__lte=watermark)
        if deleted_q is None:
            rows = rows.annotate(tomb=Value(False, output_field=BooleanField()))
        elif snapshot:
            rows = rows.exclude(deleted_q).annotate(tomb=Value(False, output_field=BooleanField()))
        else:
            rows = rows.annotate(tomb=ExpressionWrapper(deleted_q, output_field=BooleanField()))
        for row in rows.order_by("change_seq")[: limit + 1]:
            deleted = bool(row.tomb)
            changes.append(
                {
                    "entity": entity,
                    "id": row.id,
                    "op": "delete" if deleted else "upsert",
                    "change_seq": row.change_seq,
                    "row": None if deleted else row,
                    "serializer": serializer,
                }
            )
    if not snapshot:
        for tomb in SyncTombstone.objects.filter(
            user=user, change_seq__gt=after, change_seq__lte=watermark
        ).order_by("change_seq")[: limit + 1]:
            changes.append(
                {
                    "entity": tomb.entity,
                    "id": tomb.object_id,
                    "op": "delete",
                    "change_seq": tomb.change_seq,
                    "row": None,
                    "serializer": None,
                }
            )
    changes.sort(key=lambda c: c["change_seq"])
    page, has_more = changes[:limit], len(changes) > limit
    # A full page continues after its last row; otherwise everything up to the
    # watermark has been seen, gaps included.
    last = page[-1]["change_seq"] if has_more else max(watermark, after, 0)
    for change in page:
        row, serializer = change.pop("row"), change.pop("serializer")
        change["data"] = serializer(row).data if row is not None else None
    return {"changes": page, "next_cursor": encode_cursor(last), "has_more": has_more}
