"""Check-ins (R1, R3, R4, R13, R16)."""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.enums import HabitKind, Unit
from core.errors import ApiError, ErrorCode
from core.time import local_today
from habits.models import Habit, HabitConfigVersion
from habits.services.pauses import ensure_logging_on
from habits.services.rules import Errors
from tracking.models import HabitLog
from tracking.services.evaluation import evaluate_habit

CLOCK_SKEW = timedelta(hours=24)


def not_found() -> ApiError:
    return ApiError(404, ErrorCode.NOT_FOUND)


def _already_logged() -> ApiError:
    return ApiError(409, ErrorCode.CHECKIN_ALREADY_LOGGED, _("That check-in is already logged."))


def clamp_updated_at(value: datetime | None) -> tuple[datetime, bool]:
    """R13: an `updated_at` more than 24 h ahead is replaced by server time."""
    now = timezone.now()
    if value is None:
        return now, False
    if value > now + CLOCK_SKEW:
        return now, True
    return value, False


def habit_of(user: Any, habit_id: Any) -> Habit:
    habit = Habit.objects.live().select_related("user").filter(user=user, id=habit_id).first()
    if habit is None:
        raise not_found()
    return habit


def _checkins_at(habit: Habit, day: Any) -> int:
    version = (
        HabitConfigVersion.objects.filter(habit=habit, effective_from__lte=day)
        .order_by("-effective_from")
        .first()
    )
    return (version.checkins_per_day if version else habit.checkins_per_day) or 1


def validate_log(
    habit: Habit, data: dict[str, Any], instance: HabitLog | None = None
) -> dict[str, Any]:
    """Normalize and validate a log payload; returns the values to store."""
    if habit.is_session_tracked:
        raise ApiError(
            422,
            ErrorCode.HABIT_TRACKED_BY_SESSIONS,
            _("Log time on this habit with a focus session."),
        )
    errors = Errors()
    values = {
        "local_date": data.get("local_date", instance.local_date if instance else None),
        "value": data.get("value", instance.value if instance else None),
        "checkin_index": data.get("checkin_index", instance.checkin_index if instance else None),
        "negative_status": data.get(
            "negative_status", instance.negative_status if instance else None
        ),
    }
    day = values["local_date"]
    today = local_today(habit.user)
    if day is not None and (day < habit.start_date or day > today + timedelta(days=1)):
        errors.add(
            "local_date", "out_of_range", _("Pick a day between the habit's start and tomorrow.")
        )

    if habit.kind == HabitKind.NEGATIVE:
        if not values["negative_status"]:
            errors.add("negative_status", "required", _("This field is required."))
        if values["value"] is not None:
            errors.add("value", "not_allowed_for_negative", _("Not used by a habit to quit."))
        if values["checkin_index"] is not None:
            errors.add(
                "checkin_index", "not_allowed_for_negative", _("Not used by a habit to quit.")
            )
    else:
        if values["negative_status"] is not None:
            errors.add(
                "negative_status",
                "not_allowed_for_positive",
                _("Only habits to quit log relapses."),
            )
        if habit.unit == Unit.CHECK:
            index = values["checkin_index"]
            slots = _checkins_at(habit, day) if day else habit.checkins_per_day
            if index is None:
                errors.add("checkin_index", "required", _("This field is required."))
            elif not 1 <= index <= slots:
                errors.add(
                    "checkin_index", "out_of_range", _("Out of range for the check-ins per day.")
                )
            if values["value"] not in (None, Decimal("1"), 1):
                errors.add("value", "check_value", _("A check-in counts as 1."))
            values["value"] = Decimal("1")
        else:
            if values["checkin_index"] is not None:
                errors.add(
                    "checkin_index", "check_only", _("Only check habits use check-in slots.")
                )
            if values["value"] is None:
                errors.add("value", "required", _("This field is required."))
    errors.raise_if_any()

    day_value: Any = values["local_date"]
    clash = HabitLog.objects.live().filter(habit=habit, local_date=day_value)
    if instance is not None:
        clash = clash.exclude(id=instance.id)
    if habit.kind == HabitKind.NEGATIVE and clash.exists():
        raise _already_logged()
    if (
        values["checkin_index"] is not None
        and clash.filter(checkin_index=values["checkin_index"]).exists()
    ):
        raise _already_logged()
    return values


def create_log(user: Any, data: dict[str, Any]) -> tuple[HabitLog, bool]:
    """Idempotent by the client id: a replay returns the stored row (R13)."""
    existing = HabitLog.objects.filter(id=data["id"]).first()
    if existing is not None:
        if existing.user_id != user.id:
            raise not_found()
        return existing, False
    habit = habit_of(user, data["habit"])
    ensure_logging_on(habit)
    values = validate_log(habit, data)
    updated_at, _skew = clamp_updated_at(data.get("updated_at"))
    try:
        with transaction.atomic():
            log = HabitLog.objects.create(
                id=data["id"],
                user=user,
                habit=habit,
                source=data["source"],
                note=data.get("note"),
                client_created_at=data["client_created_at"],
                updated_at=updated_at,
                **values,
            )
    except IntegrityError as exc:
        raise _already_logged() from exc
    evaluate_habit(habit)
    return log, True


def update_log(log: HabitLog, data: dict[str, Any], updated_at: datetime | None = None) -> HabitLog:
    """REST edits stamp server time; sync passes the device instant (R13)."""
    habit = habit_of(log.user, log.habit_id)
    values = validate_log(habit, data, instance=log)
    for key, value in values.items():
        setattr(log, key, value)
    if "note" in data:
        log.note = data["note"]
    log.is_deleted = False
    log.updated_at = updated_at or timezone.now()
    try:
        with transaction.atomic():
            log.save()
    except IntegrityError as exc:
        raise _already_logged() from exc
    evaluate_habit(habit)
    return log


def delete_log(log: HabitLog, updated_at: datetime | None = None) -> None:
    log.is_deleted = True
    log.updated_at = updated_at or timezone.now()
    log.save(update_fields=["is_deleted", "updated_at"])
    habit = Habit.objects.filter(id=log.habit_id).first()
    if habit is not None and habit.deleted_at is None:
        evaluate_habit(habit)
