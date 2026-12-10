"""Focus sessions (R15, R16, R17)."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.errors import ApiError, field_error
from core.time import local_date_of, local_midnight
from focus.models import FocusPreset, FocusSession, FocusSource, FocusStatus
from habits.models import TIME_UNITS, Habit
from habits.services.pauses import ensure_logging_on
from integrations.models import CalendarEventInstance
from integrations.selectors.calendar import block_in_progress
from integrations.services.links import active_connection
from tracking.services.evaluation import evaluate_habit
from tracking.services.logs import clamp_updated_at, habit_of, not_found

MAX_DURATION = timedelta(hours=24)


def check_preconditions(user: Any, habit: Habit) -> None:
    """R15, in the order the client explains them."""
    if habit.link_type != "calendar":
        raise ApiError(
            422, "focus_habit_not_linked", _("Sessions need a habit linked to the calendar.")
        )
    if habit.unit not in TIME_UNITS:
        raise ApiError(
            422, "focus_unit_not_time", _("Sessions need a habit measured in minutes or hours.")
        )
    if active_connection(user) is None:
        raise ApiError(422, "focus_calendar_not_connected", _("Connect a calendar first."))
    if habit.calendar_link_broken:
        raise ApiError(
            422, "focus_calendar_link_broken", _("Relink this habit to a calendar series first.")
        )
    ensure_logging_on(habit)  # R8


def _check_times(started: datetime, ended: datetime | None, focused: int) -> None:
    if ended is None:
        return
    if ended < started:
        raise field_error("ended_at", "before_start", _("Must be after the start."))
    if ended - started > MAX_DURATION:
        raise field_error("ended_at", "too_long", _("A session lasts at most 24 hours."))
    if focused > (ended - started).total_seconds():
        raise ApiError(
            422,
            "focus_seconds_exceed_duration",
            _("Focused time cannot exceed the session's duration."),
            errors={
                "focused_seconds": [{"code": "exceeds_duration", "message": str(_("Too long."))}]
            },
        )


def _instance_of(user: Any, habit: Habit, instance_id: Any) -> CalendarEventInstance | None:
    if instance_id is None:
        return None
    instance = CalendarEventInstance.objects.filter(
        id=instance_id, user=user, series_id=habit.calendar_series_id
    ).first()
    if instance is None:
        raise field_error("event_instance", "invalid", _("Not a block of this habit's series."))
    return instance


def _config(user: Any, data: dict[str, Any]) -> tuple[FocusPreset | None, dict]:
    preset = None
    if data.get("preset"):
        preset = FocusPreset.objects.filter(id=data["preset"]).filter(user__in=[user]).first() or (
            FocusPreset.objects.filter(id=data["preset"], user__isnull=True).first()
        )
        if preset is None:
            raise field_error("preset", "does_not_exist", _("Unknown preset."))
    config = data.get("config") or (preset.config() if preset else None)
    if config is None:
        raise field_error("config", "required", _("Send a preset or a configuration."))
    return preset, config


def create_session(
    user: Any, data: dict[str, Any]
) -> tuple[FocusSession, bool, CalendarEventInstance | None]:
    existing = FocusSession.objects.filter(id=data["id"]).first()
    if existing is not None:
        if existing.user_id != user.id:
            raise not_found()
        return existing, False, None
    habit = habit_of(user, data["habit"])
    check_preconditions(user, habit)
    preset, config = _config(user, data)
    manual = data["source"] == FocusSource.MANUAL
    ended = data.get("ended_at")
    focused = data.get("focused_seconds") or 0
    if manual and (ended is None or data.get("focused_seconds") is None):
        raise field_error(
            "ended_at", "required", _("Manual sessions need an end and focused time.")
        )
    _check_times(data["started_at"], ended if manual else None, focused)
    instance = _instance_of(user, habit, data.get("event_instance"))
    updated_at, _skew = clamp_updated_at(data.get("updated_at"))
    try:
        with transaction.atomic():
            session = FocusSession.objects.create(
                id=data["id"],
                user=user,
                habit=habit,
                event_instance=instance,
                preset=preset,
                config=config,
                started_at=data["started_at"],
                ended_at=ended if manual else None,
                focused_seconds=focused if manual else 0,
                cycles_completed=data.get("cycles_completed") or 0,
                status=FocusStatus.COMPLETED if manual else FocusStatus.IN_PROGRESS,
                source=data["source"],
                note=data.get("note"),
                updated_at=updated_at,
            )
    except IntegrityError as exc:
        raise ApiError(
            409, "focus_session_running", _("Finish your running session first.")
        ) from exc
    if manual:
        evaluate_habit(habit)
    suggestion = (
        None if instance else block_in_progress(user, habit.calendar_series_id, data["started_at"])
    )
    return session, True, suggestion


def update_session(session: FocusSession, data: dict[str, Any]) -> FocusSession:
    habit = habit_of(session.user, session.habit_id)
    if "status" in data:
        session.status = data["status"]
        if session.ended_at is None and "ended_at" not in data:
            raise field_error("ended_at", "required", _("Send when the session ended."))
    for field in ("ended_at", "focused_seconds", "cycles_completed", "note"):
        if field in data:
            setattr(session, field, data[field])
    if "event_instance" in data:
        session.event_instance = _instance_of(session.user, habit, data["event_instance"])
    if session.ended_at is not None and session.status == FocusStatus.IN_PROGRESS:
        raise field_error("status", "required", _("Close the session as completed or interrupted."))
    _check_times(session.started_at, session.ended_at, session.focused_seconds)
    session.updated_at = timezone.now()
    session.save()
    evaluate_habit(habit)
    return session


def delete_session(session: FocusSession, updated_at: datetime | None = None) -> None:
    session.is_deleted = True
    session.updated_at = updated_at or timezone.now()
    session.save(update_fields=["is_deleted", "updated_at"])
    habit = Habit.objects.filter(id=session.habit_id, deleted_at__isnull=True).first()
    if habit is not None:
        evaluate_habit(habit)


def sync_session(
    user: Any, data: dict[str, Any], existing: FocusSession | None, updated_at: datetime
) -> FocusSession:
    """R13: store the full session state pushed by a device (create or replace)."""
    habit = habit_of(user, data["habit"])
    status = data["status"]
    ended = data.get("ended_at")
    focused = data.get("focused_seconds") or 0
    if status == FocusStatus.IN_PROGRESS and ended is not None:
        raise field_error("status", "required", _("Close the session as completed or interrupted."))
    if status != FocusStatus.IN_PROGRESS and ended is None:
        raise field_error("ended_at", "required", _("Send when the session ended."))
    if existing is None:
        check_preconditions(user, habit)
    elif existing.habit_id != habit.id:
        raise field_error("habit", "immutable", _("A session cannot move to another habit."))
    _check_times(data["started_at"], ended, focused)
    preset, config = _config(user, data)
    instance = _instance_of(user, habit, data.get("event_instance"))
    session = existing or FocusSession(id=data["id"], user=user, habit=habit)
    session.event_instance = instance
    session.preset = preset
    session.config = config
    session.started_at = data["started_at"]
    session.ended_at = ended
    session.focused_seconds = focused
    session.cycles_completed = data.get("cycles_completed") or 0
    session.status = status
    session.source = data["source"]
    session.note = data.get("note")
    session.is_deleted = False
    session.updated_at = updated_at
    try:
        with transaction.atomic():
            session.save()
    except IntegrityError as exc:
        raise ApiError(
            409, "focus_session_running", _("Finish your running session first.")
        ) from exc
    evaluate_habit(habit)
    return session


def split_by_local_date(user: Any, start: datetime, end: datetime, seconds: int) -> dict[date, int]:
    """R16: focused seconds per local date, in proportion to the wall-clock overlap."""
    if seconds <= 0 or end <= start:
        return {}
    total = (end - start).total_seconds()
    out: dict[date, int] = {}
    day = local_date_of(user, start)
    assigned = 0
    while True:
        day_start = max(start, local_midnight(user, day))
        day_end = min(end, local_midnight(user, day + timedelta(days=1)))
        if day_end > day_start:
            share = int(seconds * (day_end - day_start).total_seconds() / total)
            out[day] = share
            assigned += share
        if day_end >= end:
            break
        day += timedelta(days=1)
    last = max(out)
    out[last] += seconds - assigned
    return out


def session_values(habit: Habit, start: date, end: date) -> dict[date, Decimal]:
    """Registered value provider: the habit's daily time from its sessions."""
    user = habit.user
    window_start = local_midnight(user, start)
    window_end = local_midnight(user, end + timedelta(days=1))
    seconds: dict[date, int] = {}
    sessions = FocusSession.objects.live().filter(
        habit=habit, ended_at__isnull=False, started_at__lt=window_end, ended_at__gt=window_start
    )
    for session in sessions:
        if session.ended_at is None:
            continue
        for day, value in split_by_local_date(
            user, session.started_at, session.ended_at, session.focused_seconds
        ).items():
            if start <= day <= end:
                seconds[day] = seconds.get(day, 0) + value
    divisor = Decimal(3600 if habit.unit == "hours" else 60)
    return {
        day: (Decimal(value) / divisor).quantize(Decimal("0.01")) for day, value in seconds.items()
    }


def minutes_by_source(
    habit_ids: list[Any], start: datetime, end: datetime
) -> dict[Any, dict[str, int]]:
    """Timer and manual minutes per habit for sessions that started in [start, end)."""
    out: dict[Any, dict[str, int]] = {}
    for session in FocusSession.objects.live().filter(
        habit_id__in=habit_ids, ended_at__isnull=False, started_at__gte=start, started_at__lt=end
    ):
        bucket = out.setdefault(session.habit_id, {"timer": 0, "manual": 0, "sessions": 0})
        bucket[session.source] += session.focused_seconds // 60
        bucket["sessions"] += 1
    return out


def export_sessions(user: Any) -> list[dict[str, Any]]:
    return [
        {
            "id": str(s.id),
            "habit": str(s.habit_id),
            "started_at": s.started_at,
            "ended_at": s.ended_at,
            "focused_seconds": s.focused_seconds,
            "status": s.status,
            "source": s.source,
            "note": s.note or "",
        }
        for s in FocusSession.objects.live().filter(user=user).order_by("started_at")
    ]
