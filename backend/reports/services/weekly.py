"""Weekly report (R11), generated when the user's week closes."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import partial
from typing import Any

from django.db import transaction
from django.db.models import Max, Sum
from django.utils import timezone

from core.periods import week_number, week_start
from core.time import local_midnight, local_today
from focus.services.sessions import minutes_by_source
from habits.models import Habit
from reports.models import WeeklyReport
from tracking.models import PeriodResult

ZERO = Decimal("0")


def _num(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def planned_minutes(
    user: Any, series_ids: list[Any], start: datetime, end: datetime
) -> dict[Any, int]:
    """R17: durations of non-cancelled, timed instances of each series in the range."""
    from integrations.models import CalendarEventInstance

    out: dict[Any, int] = {}
    for instance in CalendarEventInstance.objects.filter(
        user=user, series_id__in=series_ids, start_at__lt=end, end_at__gt=start, is_all_day=False
    ).exclude(status="cancelled"):
        overlap = min(instance.end_at, end) - max(instance.start_at, start)
        out[instance.series_id] = out.get(instance.series_id, 0) + int(
            overlap.total_seconds() // 60
        )
    return out


def best_streaks(habit_ids: list[Any], week_end: date) -> dict[Any, int]:
    """R11: the longest streak each habit reached up to the end of the week."""
    rows = (
        PeriodResult.objects.filter(habit_id__in=habit_ids, period_start__lte=week_end)
        .values("habit_id")
        .annotate(best=Max("streak_after"))
    )
    return {row["habit_id"]: int(row["best"] or 0) for row in rows}


def daily_days(results: list[PeriodResult]) -> tuple[int, int]:
    """R11 `days_due` and `days_met` of one habit: its closed daily periods of the
    week and those met; a period protected by a freeze is due, not met."""
    daily = [r for r in results if r.config_version.frequency == "daily"]
    return len(daily), sum(1 for r in daily if r.met_minimum)


def _habit_line(
    habit: Habit, results: list[PeriodResult], focus: dict | None, best_streak: int = 0
) -> dict[str, Any]:
    config = results[-1].config_version
    protected = any(r.protected_by_freeze for r in results)
    line: dict[str, Any] = {
        "habit": str(habit.id),
        "title": habit.title,
        "kind": habit.kind,
        "unit": config.unit,
        "frequency": config.frequency,
        "minimum": _num(config.minimum),
        "target": _num(config.target),
        "total_value": None,
        "daily_average": None,
        "met_minimum": False,
        "met_target": False,
        "clean_days": None,
        "due_days": None,
        "protected_by_freeze": protected,
        "best_streak": best_streak,
        "focus": focus,
    }
    if habit.kind == "negative":
        # R4: total_value counts relapse days, qualifying_days the clean ones.
        clean = sum(r.qualifying_days or 0 for r in results)
        line["clean_days"] = clean
        line["due_days"] = clean + sum(int(r.total_value) for r in results)
        line["met_minimum"] = all(r.met_minimum or r.protected_by_freeze for r in results)
        return line
    total = sum((r.total_value for r in results), ZERO)
    line["total_value"] = float(total)
    if config.frequency == "daily":
        average = (total / len(results)).quantize(Decimal("0.01"))
        line["daily_average"] = float(average)
        line["due_days"] = len(results)
        line["met_minimum"] = config.minimum is not None and average >= config.minimum
        line["met_target"] = config.target is not None and average >= config.target
    else:
        line["met_minimum"] = all(r.met_minimum or r.protected_by_freeze for r in results)
        line["met_target"] = all(r.met_target for r in results)
    return line


def build_payload(user: Any, start: date) -> dict[str, Any]:
    from gamification.models import CoinTransaction, StreakFreeze

    end = start + timedelta(days=6)
    habits = list(Habit.objects.live().filter(user=user, start_date__lte=end))
    results_by_habit: dict[Any, list[PeriodResult]] = {}
    for result in (
        PeriodResult.objects.filter(
            user=user, habit__in=habits, period_end__gte=start, period_end__lte=end
        )
        .select_related("config_version")
        .order_by("period_start")
    ):
        results_by_habit.setdefault(result.habit_id, []).append(result)
    range_start, range_end = local_midnight(user, start), local_midnight(
        user, end + timedelta(days=1)
    )
    tracked = [h for h in habits if h.is_session_tracked]
    minutes = minutes_by_source([h.id for h in tracked], range_start, range_end)
    planned = planned_minutes(
        user,
        [h.calendar_series_id for h in tracked if h.calendar_series_id],
        range_start,
        range_end,
    )
    best = best_streaks(list(results_by_habit), end)
    lines = []
    days_due = days_met = 0
    for habit in habits:
        results = results_by_habit.get(habit.id)
        if not results:
            continue
        due, met = daily_days(results)
        days_due += due
        days_met += met
        focus = None
        if habit.is_session_tracked:
            spent = minutes.get(habit.id, {})
            focus = {
                "planned_minutes": planned.get(habit.calendar_series_id, 0),
                "timer_minutes": spent.get("timer", 0),
                "manual_minutes": spent.get("manual", 0),
            }
        lines.append(_habit_line(habit, results, focus, best.get(habit.id, 0)))
    net = (
        CoinTransaction.objects.filter(user=user, period_start__range=(start, end))
        .exclude(reason="streak_freeze_purchase")
        .aggregate(total=Sum("amount"))["total"]
    )
    coins = max(int(net or 0), 0)
    focus_lines = [line["focus"] for line in lines if line["focus"]]
    return {
        "summary": {
            "habits_due": len(lines),
            "habits_met": sum(1 for line in lines if line["met_minimum"]),
            "habits_met_target": sum(1 for line in lines if line["met_target"]),
            "timer_minutes": sum(f["timer_minutes"] for f in focus_lines),
            "manual_minutes": sum(f["manual_minutes"] for f in focus_lines),
            "planned_minutes": sum(f["planned_minutes"] for f in focus_lines),
            "coins_earned": coins,
            "freezes_used": StreakFreeze.objects.filter(
                user=user, used_for_period_start__range=(start, end)
            ).count(),
            "best_streak": max((line["best_streak"] for line in lines), default=0),
            "days_due": days_due,
            "days_met": days_met,
        },
        "habits": lines,
    }


def generate(user: Any, start: date, now: datetime | None = None) -> WeeklyReport:
    from notifications.services.receivers import on_weekly_report

    payload = build_payload(user, start)
    report, created = WeeklyReport.objects.update_or_create(
        user=user,
        week_start=start,
        defaults={
            "week_end": start + timedelta(days=6),
            "week_number": week_number(start),
            "payload": payload,
            "generated_at": now or timezone.now(),
        },
    )
    if created:
        on_weekly_report(user.id, start)
    return report


def enqueue_report(user_id: Any, start: date) -> None:
    """Queue `generate_weekly_report` once the current transaction commits, so the
    task reads the period results that triggered it."""
    from reports.tasks import generate_weekly_report

    transaction.on_commit(partial(generate_weekly_report.delay, str(user_id), start.isoformat()))


def on_user_evaluated(sender: Any, user: Any, now: datetime, **kwargs: Any) -> None:
    """Right after the week closes (the first evaluation of its next day)."""
    yesterday = local_today(user, now) - timedelta(days=1)
    start = week_start(yesterday, user.week_start_day)
    if (
        yesterday == start + timedelta(days=6)
        and not WeeklyReport.objects.filter(user=user, week_start=start).exists()
    ):
        enqueue_report(user.id, start)


def on_period_evaluated(
    sender: Any, result: PeriodResult, previous: Any = None, **kwargs: Any
) -> None:
    """A late edit of a reported week regenerates that report."""
    if previous is None:
        return
    report = WeeklyReport.objects.filter(
        user_id=result.user_id,
        week_start__lte=result.period_end,
        week_end__gte=result.period_end,
    ).first()
    if report is not None:
        enqueue_report(report.user_id, report.week_start)


def export_reports(user: Any) -> list[dict[str, Any]]:
    return [
        {"week_start": r.week_start, "week_end": r.week_end, "summary": r.payload.get("summary")}
        for r in WeeklyReport.objects.filter(user=user).order_by("week_start")
    ]
