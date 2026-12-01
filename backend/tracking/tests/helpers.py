"""Builders for rule tests: habits that started in the past, logs on given days."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from core.periods import period_bounds
from habits.models import Habit, HabitConfigVersion
from tracking.models import HabitLog

# Monday 9 November 2026, 15:00 UTC = 10:00 in America/Bogota.
NOW = datetime(2026, 11, 9, 15, 0, tzinfo=UTC)
TODAY = date(2026, 11, 9)


def make_habit(user, start: date, **config) -> Habit:
    kind = config.pop("kind", "positive")
    defaults = {
        "unit": "check" if kind == "negative" else "liters",
        "minimum": None if kind == "negative" else Decimal("1.5"),
        "target": None,
        "frequency": "daily",
        "schedule_days": None,
        "times_per_period": None,
        "checkins_per_day": 1,
    }
    defaults.update(config)
    effective = period_bounds(defaults["frequency"], start, user.week_start_day)[0]
    habit = Habit.objects.create(
        user=user,
        kind=kind,
        title="Habit",
        start_date=start,
        config_effective_from=effective,
        **defaults,
    )
    HabitConfigVersion.objects.create(user=user, habit=habit, effective_from=effective, **defaults)
    return habit


def log(habit: Habit, day: date, value=None, **extra) -> HabitLog:
    if habit.kind == "negative":
        extra.setdefault("negative_status", "clean")
    elif habit.unit == "check":
        value = Decimal("1")
        extra.setdefault("checkin_index", 1)
    return HabitLog.objects.create(
        id=uuid.uuid4(),
        user=habit.user,
        habit=habit,
        local_date=day,
        value=None if value is None else Decimal(str(value)),
        source="manual",
        client_created_at=NOW,
        updated_at=NOW,
        **extra,
    )


def days_before(n: int) -> date:
    return TODAY - timedelta(days=n)
