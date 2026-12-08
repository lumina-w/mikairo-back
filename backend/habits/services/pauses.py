"""Paused evaluation of archived habits with `keep_logging = false` (R8).

`sync_pause` keeps the habit's `HabitPause` rows in step with its state:
a pause opens on the local day the habit becomes archived with logging off
and closes on the local day it is unarchived or logging is turned back on.
`paused_checker` answers whether a local day belongs to any pause, so the
evaluation skips those days on every later run too.
"""

from collections.abc import Callable, Iterable
from datetime import date
from typing import Any

from django.utils.translation import gettext_lazy as _

from core.errors import ApiError
from core.time import local_today
from habits.models import Habit, HabitPause

PausedRange = tuple[date, date | None]


def sync_pause(habit: Habit, today: date | None = None) -> None:
    """Open or close the habit's pause to match `habit.logging_off`."""
    today = today or local_today(habit.user)
    current = HabitPause.objects.filter(habit=habit, ends_on__isnull=True).first()
    if habit.logging_off and current is None:
        HabitPause.objects.create(user_id=habit.user_id, habit=habit, starts_on=today)
    elif not habit.logging_off and current is not None:
        if today <= current.starts_on:
            current.delete()  # paused and resumed on the same day: nothing skipped
        else:
            current.ends_on = today
            current.save(update_fields=["ends_on", "updated_at"])


def paused_ranges(habit: Habit) -> list[PausedRange]:
    return list(HabitPause.objects.filter(habit=habit).values_list("starts_on", "ends_on"))


def paused_checker(ranges: Iterable[PausedRange]) -> Callable[[date], bool]:
    frozen = list(ranges)

    def is_paused(day: date) -> bool:
        return any(start <= day and (end is None or day < end) for start, end in frozen)

    return is_paused


def ensure_logging_on(habit: Any) -> None:
    """R8: new logs and sessions of a habit with logging off are refused."""
    if habit.logging_off:
        raise ApiError(
            422,
            "habit_logging_off",
            _("Logging is off for this archived habit. Turn it on to log again."),
        )
