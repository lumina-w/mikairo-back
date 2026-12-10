"""Read models of the Today, Week and Calendar views (R3, R4, R5, R8, R10, R12)."""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.utils import timezone

from core.enums import Frequency, HabitKind
from core.periods import is_due, week_number, week_start
from core.time import daterange, local_midnight, local_today
from habits.models import Habit, HabitConfigVersion, HabitPause, HabitStatus
from habits.services.pauses import paused_checker
from tracking.models import HabitLog, NegativeStatus, PeriodResult
from tracking.services.evaluation import (
    Outcome,
    Period,
    day_values,
    open_period_progress,
    version_on,
    versions_of,
)

ZERO = Decimal("0")
CLOSED_DAILY = {"met", "partial", "missed", "clean", "relapse", "protected"}


def week_info(start: date) -> dict[str, Any]:
    return {"number": week_number(start), "start": start, "end": start + timedelta(days=6)}


def summary_of(habit: Habit) -> dict[str, Any]:
    category = habit.category if habit.category_id else None
    return {
        "id": habit.id,
        "title": habit.title,
        "kind": habit.kind,
        "category": habit.category_id,
        "category_color": category.color if category is not None else None,
        "unit": habit.unit,
        "link_type": habit.link_type,
        "status": habit.status,
        "calendar_link_broken": habit.calendar_link_broken,
    }


def live_habits(user: Any, started_by: date, active_only: bool = False) -> list[Habit]:
    qs = Habit.objects.live().filter(user=user, start_date__lte=started_by)
    if active_only:
        qs = qs.filter(status=HabitStatus.ACTIVE)
    return list(qs.select_related("category", "user").order_by("sort_order", "created_at"))


def _never_paused(day: date) -> bool:
    return False


@dataclass
class HabitDays:
    """Everything the views need about one habit over a date range."""

    habit: Habit
    versions: list[HabitConfigVersion]
    values: dict[date, Decimal]
    relapses: set[date]
    logs: dict[date, list[HabitLog]] = field(default_factory=dict)
    results: list[PeriodResult] = field(default_factory=list)
    paused: Callable[[date], bool] = _never_paused

    def version(self, day: date) -> HabitConfigVersion:
        return version_on(self.versions, day)

    def result_on(self, day: date) -> PeriodResult | None:
        for result in self.results:
            if result.period_start <= day <= result.period_end:
                return result
        return None


def load(habits: list[Habit], start: date, end: date) -> dict[Any, HabitDays]:
    """Batch the logs and results of the range; session values per linked habit."""
    logs: dict[Any, dict[date, list[HabitLog]]] = defaultdict(lambda: defaultdict(list))
    for entry in (
        HabitLog.objects.live()
        .filter(habit__in=habits, local_date__range=(start, end))
        .order_by("local_date", "created_at")
    ):
        logs[entry.habit_id][entry.local_date].append(entry)
    results: dict[Any, list[PeriodResult]] = defaultdict(list)
    for result in PeriodResult.objects.filter(
        habit__in=habits, period_end__gte=start, period_start__lte=end
    ).order_by("period_start"):
        results[result.habit_id].append(result)
    pauses: dict[Any, list[tuple[date, date | None]]] = defaultdict(list)
    for pause in HabitPause.objects.filter(habit__in=habits, starts_on__lte=end).exclude(
        ends_on__lte=start
    ):
        pauses[pause.habit_id].append((pause.starts_on, pause.ends_on))
    out = {}
    for habit in habits:
        if habit.is_session_tracked:
            values, relapses = day_values(habit, start, end)
        else:
            values, relapses = defaultdict(lambda: ZERO), set()
            for day, entries in logs[habit.id].items():
                for entry in entries:
                    if entry.negative_status == NegativeStatus.RELAPSE:
                        relapses.add(day)
                    elif entry.value is not None:
                        values[day] += entry.value
        out[habit.id] = HabitDays(
            habit=habit,
            versions=versions_of(habit),
            values=values,
            relapses=relapses,
            logs=logs[habit.id],
            results=results[habit.id],
            paused=paused_checker(pauses[habit.id]) if habit.id in pauses else _never_paused,
        )
    return out


def day_status(data: HabitDays, day: date, today: date) -> str:
    """R3 and R4 status of one day cell."""
    habit = data.habit
    if day < habit.start_date or data.paused(day):
        return "not_due"  # paused days of R8 are skipped like not due days
    version = data.version(day)
    value = data.values.get(day, ZERO)
    if version.frequency != Frequency.DAILY:
        return "logged" if data.logs.get(day) or value > 0 else "empty"
    if not is_due(version.frequency, version.schedule_days, day):
        return "not_due"
    result = data.result_on(day) if day < today else None
    protected = bool(result and result.protected_by_freeze)
    if habit.kind == HabitKind.NEGATIVE:
        if day in data.relapses:
            return "protected" if protected else "relapse"
        if day > today:
            return "pending"
        if day == today:
            return "clean" if data.logs.get(day) else "pending"
        return "clean"
    minimum = version.minimum or ZERO
    if value >= minimum and value > 0:
        return "met"
    if day >= today:
        return "pending"
    if protected:
        return "protected"
    return "partial" if value > 0 else "missed"


def _elapsed_ratio(user: Any, start: date, end: date, now: datetime) -> float:
    begin = local_midnight(user, start)
    finish = local_midnight(user, end + timedelta(days=1))
    total = (finish - begin).total_seconds()
    return max(0.0, min(1.0, (now - begin).total_seconds() / total)) if total else 1.0


def _progress(
    period: Period, outcome: Outcome | None, result: PeriodResult | None
) -> dict[str, Any]:
    version = result.config_version if result is not None else period.version
    source: Any = result if result is not None else outcome
    return {
        "period_start": result.period_start if result is not None else period.start,
        "period_end": result.period_end if result is not None else period.end,
        "total_value": source.total_value if source is not None else ZERO,
        "minimum": version.minimum,
        "target": version.target,
        "qualifying_days": source.qualifying_days if source is not None else None,
        "required_days": version.times_per_period,
        "met_minimum": bool(
            source and (source.met_minimum or getattr(source, "protected_by_freeze", False))
        ),
        "met_target": bool(source and source.met_target),
    }


def period_progress(data: HabitDays, day: date, today: date, now: datetime) -> dict[str, Any]:
    """The period containing `day`: the stored result when closed, else the open progress."""
    habit = data.habit
    stored = data.result_on(day) if day < today else None
    if stored is None:
        stored = (
            PeriodResult.objects.filter(habit=habit, period_start__lte=day, period_end__gte=day)
            .select_related("config_version")
            .first()
        )
    if stored is not None and stored.period_end < today:
        progress = _progress(
            Period(stored.period_start, stored.period_end, stored.config_version), None, stored
        )
        progress["at_risk"] = False
        return progress
    planned = open_period_progress(habit, day)
    if planned is None:
        version = data.version(day)
        period = Period(day, day, version)
        progress = _progress(period, None, None)
    else:
        period, outcome = planned
        progress = _progress(period, outcome, None)
    if habit.kind == HabitKind.NEGATIVE:
        window = {day - timedelta(days=n) for n in range(7)}
        recent = HabitLog.objects.live().filter(
            habit=habit, negative_status=NegativeStatus.RELAPSE, local_date__in=window
        )
        progress["at_risk"] = recent.exists()
    else:
        ratio = _elapsed_ratio(habit.user, progress["period_start"], progress["period_end"], now)
        progress["at_risk"] = not progress["met_minimum"] and ratio > settings.AT_RISK_ELAPSED_RATIO
    return progress


def calendar_blocks(
    user: Any, habits: list[Habit], day: date, now: datetime
) -> list[dict[str, Any]]:
    from integrations.selectors.calendar import instances_between

    linked: dict[Any, list[Any]] = defaultdict(list)
    for habit in habits:
        if habit.calendar_series_id and not habit.calendar_link_broken:
            linked[habit.calendar_series_id].append(habit.id)
    if not linked:
        return []
    instances = instances_between(
        user, local_midnight(user, day), local_midnight(user, day + timedelta(days=1))
    ).filter(series_id__in=list(linked), is_all_day=False)
    return [
        {
            "instance": i.id,
            "series": i.series_id,
            "title": i.title or i.series.title,
            "start_at": i.start_at,
            "end_at": i.end_at,
            "in_progress": i.start_at <= now < i.end_at,
            "habits": linked[i.series_id],
        }
        for i in instances
    ]


def _today_line(data: HabitDays, day: date) -> dict[str, Any]:
    entries = data.logs.get(day, [])
    negative = next((e.negative_status for e in entries if e.negative_status), None)
    focused = None
    if data.habit.is_session_tracked:
        from focus.models import FocusSession
        from focus.services.sessions import split_by_local_date

        seconds = 0
        user = data.habit.user
        begin, finish = local_midnight(user, day), local_midnight(user, day + timedelta(days=1))
        for session in FocusSession.objects.live().filter(
            habit=data.habit, started_at__lt=finish, ended_at__gt=begin
        ):
            if session.ended_at is not None:
                seconds += split_by_local_date(
                    user, session.started_at, session.ended_at, session.focused_seconds
                ).get(day, 0)
        focused = seconds // 60
    return {
        "total_value": data.values.get(day, ZERO),
        "logs_count": len(entries),
        "checkins_done": sorted(e.checkin_index for e in entries if e.checkin_index),
        "checkins_per_day": data.version(day).checkins_per_day or 1,
        "negative_status": negative,
        "focused_minutes": focused,
    }


def today_view(user: Any, day: date | None = None, now: datetime | None = None) -> dict[str, Any]:
    from gamification.models import FreezeStatus, StreakFreeze
    from notifications.models import Notification
    from tracking.models import Milestone

    now = now or timezone.now()
    today = local_today(user, now)
    day = day or today
    habits = live_habits(user, day, active_only=True)  # archived habits never appear (R8)
    loaded = load(habits, day - timedelta(days=6), day)
    blocks = calendar_blocks(user, habits, day, now)
    lines: list[dict[str, Any]] = []
    for habit in habits:
        data = loaded[habit.id]
        version = data.version(day)
        progress = period_progress(data, day, today, now)
        if version.frequency == Frequency.DAILY:
            due = is_due(version.frequency, version.schedule_days, day)
        else:
            due = not progress["met_minimum"]
        block = next(
            (
                b
                for b in blocks
                if habit.id in b["habits"] and (b["in_progress"] or b["end_at"] > now)
            ),
            None,
        )
        priority = 0 if block is not None and block["in_progress"] else 1
        lines.append(
            {
                "habit": summary_of(habit),
                "is_due_today": due,
                "priority": priority,
                "period": progress,
                "today": _today_line(data, day),
                "streak": {"current": habit.current_streak, "best": habit.best_streak},
                "calendar_block": block,
            }
        )
    lines.sort(key=lambda line: line["priority"])
    due_lines = [line for line in lines if line["is_due_today"]]
    met = sum(1 for line in due_lines if _met_today(line))
    first = week_start(day, user.week_start_day)
    week_days = [
        {key: item[key] for key in ("date", "due", "met", "completion_rate")}
        for item in daily_compliance(user, first, first + timedelta(days=6), now=now)
    ]
    return {
        "date": day,
        "week": week_info(first),
        "week_days": week_days,
        "summary": {
            "due": len(due_lines),
            "met": met,
            "pending": len(due_lines) - met,
            "at_risk": sum(1 for line in lines if line["period"]["at_risk"]),
        },
        "wallet": {
            "balance": user.coin_balance,
            "available_freezes": StreakFreeze.objects.filter(
                user=user, status=FreezeStatus.AVAILABLE
            ).count(),
        },
        "habits": lines,
        "calendar_blocks": blocks,
        "unread_notifications": Notification.objects.filter(
            user=user, read_at__isnull=True
        ).count(),
        "unseen_milestones": Milestone.objects.filter(
            user=user, seen_at__isnull=True, revoked_at__isnull=True, habit__deleted_at__isnull=True
        ).count(),
    }


def _met_today(line: dict[str, Any]) -> bool:
    if line["habit"]["kind"] == HabitKind.NEGATIVE:
        return line["today"]["negative_status"] == NegativeStatus.CLEAN
    return bool(line["period"]["met_minimum"])


def _week_counters(
    data: HabitDays, cells: list[dict[str, Any]], start: date, today: date, now: datetime
) -> dict[str, Any]:
    habit = data.habit
    total = sum((cell["total_value"] for cell in cells), ZERO)
    due = [c for c in cells if c["status"] not in ("not_due", "logged", "empty")]
    met_days = sum(1 for c in due if c["status"] in ("met", "clean", "protected"))
    end = start + timedelta(days=6)
    version = data.version(min(end, today) if end >= habit.start_date else end)
    if version.frequency == Frequency.DAILY:
        if habit.kind == HabitKind.NEGATIVE:
            met_minimum = bool(due) and not any(c["status"] == "relapse" for c in due)
            met_target = False
        else:
            average = total / len(due) if due else ZERO
            met_minimum = bool(due) and version.minimum is not None and average >= version.minimum
            met_target = bool(due) and version.target is not None and average >= version.target
    else:
        anchor = min(end, today)
        progress = period_progress(data, anchor, today, now) if anchor >= habit.start_date else None
        met_minimum = bool(progress and progress["met_minimum"])
        met_target = bool(progress and progress["met_target"])
    return {
        "due_days": len(due),
        "met_days": met_days,
        "total_value": total,
        "met_minimum": met_minimum,
        "met_target": met_target,
    }


def _cell(data: HabitDays, day: date, today: date) -> dict[str, Any]:
    return {
        "date": day,
        "status": day_status(data, day, today),
        "total_value": data.values.get(day, ZERO),
        "logs_count": len(data.logs.get(day, [])),
    }


def week_view(user: Any, start: date, now: datetime | None = None) -> dict[str, Any]:
    from reports.models import WeeklyReport

    now = now or timezone.now()
    today = local_today(user, now)
    days = daterange(start, start + timedelta(days=6))
    habits = live_habits(user, days[-1])
    loaded = load(habits, start, days[-1])
    rows = []
    for habit in habits:
        data = loaded[habit.id]
        cells = [_cell(data, day, today) for day in days]
        rows.append(
            {
                "habit": summary_of(habit),
                "cells": cells,
                "counters": _week_counters(data, cells, start, today, now),
            }
        )
    return {
        "week": week_info(start),
        "days": days,
        "habits": rows,
        "report_available": WeeklyReport.objects.filter(user=user, week_start=start).exists(),
    }


def daily_compliance(
    user: Any,
    first: date,
    last: date,
    habits: list[Habit] | None = None,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Per-day counts of daily habit statuses; the rate only covers closed days."""
    now = now or timezone.now()
    today = local_today(user, now)
    habits = live_habits(user, last) if habits is None else habits
    loaded = load(habits, first, last)
    out = []
    for day in daterange(first, last):
        counts = dict.fromkeys(
            ("met", "partial", "missed", "relapse", "protected", "pending", "clean"), 0
        )
        for habit in habits:
            status = day_status(loaded[habit.id], day, today)
            if status in counts:
                counts[status] += 1
        due = sum(counts.values())
        closed = due - counts["pending"]
        met = counts["met"] + counts["clean"]
        out.append(
            {
                "date": day,
                "due": due,
                "met": met,
                "partial": counts["partial"],
                "missed": counts["missed"],
                "relapse": counts["relapse"],
                "protected": counts["protected"],
                "completion_rate": (
                    round((met + counts["protected"]) / closed, 4) if closed else None
                ),
            }
        )
    return out


def month_view(user: Any, year: int, month: int, now: datetime | None = None) -> dict[str, Any]:
    first = date(year, month, 1)
    last = (date(year + month // 12, month % 12 + 1, 1)) - timedelta(days=1)
    return {"year": year, "month": month, "days": daily_compliance(user, first, last, now=now)}


def day_view(user: Any, day: date, now: datetime | None = None) -> dict[str, Any]:
    from focus.models import FocusSession
    from integrations.selectors.calendar import instances_between

    now = now or timezone.now()
    today = local_today(user, now)
    habits = live_habits(user, day)
    loaded = load(habits, day, day)
    begin, finish = local_midnight(user, day), local_midnight(user, day + timedelta(days=1))
    sessions: dict[Any, list[Any]] = defaultdict(list)
    for session in (
        FocusSession.objects.live()
        .filter(user=user, habit__in=habits, started_at__lt=finish)
        .exclude(ended_at__lte=begin)
        .order_by("started_at")
    ):
        sessions[session.habit_id].append(session)
    lines: list[dict[str, Any]] = []
    for habit in habits:
        data = loaded[habit.id]
        lines.append(
            {
                "habit": summary_of(habit),
                "status": day_status(data, day, today),
                "total_value": data.values.get(day, ZERO),
                "logs": data.logs.get(day, []),
                "sessions": sessions.get(habit.id, []),
            }
        )
    return {"date": day, "habits": lines, "events": list(instances_between(user, begin, finish))}
