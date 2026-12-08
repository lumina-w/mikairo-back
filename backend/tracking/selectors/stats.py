"""Habit stats and history (GET /habits/{id}/stats and /history)."""

import calendar
from datetime import date
from decimal import Decimal
from typing import Any

from django.db.models import QuerySet

from core.periods import week_start
from core.time import local_today
from habits.models import Habit
from tracking.models import PeriodResult
from tracking.services.evaluation import open_period_progress

ZERO = Decimal("0")


def stats_range(period: str, anchor: date, week_start_day: int) -> tuple[date, date]:
    if period == "week":
        start = week_start(anchor, week_start_day)
        return start, date.fromordinal(start.toordinal() + 6)
    if period == "month":
        return anchor.replace(day=1), anchor.replace(
            day=calendar.monthrange(anchor.year, anchor.month)[1]
        )
    first_month = 3 * ((anchor.month - 1) // 3) + 1
    last_month = first_month + 2
    return (
        date(anchor.year, first_month, 1),
        date(anchor.year, last_month, calendar.monthrange(anchor.year, last_month)[1]),
    )


def habit_stats(habit: Habit, period: str, anchor: date | None) -> dict[str, Any]:
    today = local_today(habit.user)
    start, end = stats_range(period, anchor or today, habit.user.week_start_day)
    results = list(
        PeriodResult.objects.filter(
            habit=habit, period_start__gte=start, period_start__lte=end
        ).order_by("period_start")
    )
    series = [
        {
            "period_start": r.period_start,
            "period_end": r.period_end,
            "total_value": r.total_value,
            "met_minimum": r.met_minimum,
            "met_target": r.met_target,
            "protected_by_freeze": r.protected_by_freeze,
            "is_open": False,
        }
        for r in results
    ]
    due = len(results)
    met = sum(1 for r in results if r.met_minimum)
    met_target = sum(1 for r in results if r.met_target)
    protected = sum(1 for r in results if r.protected_by_freeze)
    total = sum((r.total_value for r in results), ZERO)

    current = open_period_progress(habit, today)
    if current is not None:
        open_period, outcome = current
        if outcome is not None and start <= open_period.start <= end:
            series.append(
                {
                    "period_start": open_period.start,
                    "period_end": open_period.end,
                    "total_value": outcome.total_value,
                    "met_minimum": outcome.met_minimum,
                    "met_target": outcome.met_target,
                    "protected_by_freeze": False,
                    "is_open": True,
                }
            )
            total += outcome.total_value
            if outcome.met_minimum and habit.kind == "positive":
                due += 1
                met += 1
                met_target += 1 if outcome.met_target else 0

    return {
        "habit": habit.id,
        "period": period,
        "range_start": start,
        "range_end": end,
        "periods_due": due,
        "periods_met": met,
        "periods_met_target": met_target,
        "periods_protected": protected,
        "compliance_rate": round(met / due, 4) if due else None,
        "total_value": total,
        "average_per_period": (total / len(series)).quantize(Decimal("0.01")) if series else None,
        "focus": None,
        "current_streak": habit.current_streak,
        "best_streak": habit.best_streak,
        "series": series,
    }


def history_for(habit: Habit, start: date | None, end: date | None) -> QuerySet[PeriodResult]:
    qs = PeriodResult.objects.filter(habit=habit).select_related("config_version", "habit__user")
    if start:
        qs = qs.filter(period_start__gte=start)
    if end:
        qs = qs.filter(period_start__lte=end)
    return qs.order_by("-period_start")
