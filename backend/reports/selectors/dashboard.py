"""Dashboard read models (R5, R10, R16, R17, R18), filtered by period, category and kind."""

from datetime import date, datetime, timedelta
from typing import Any

from django.db.models import Sum
from django.utils import timezone

from core.periods import week_number, week_start
from core.time import local_midnight, local_today
from focus.services.sessions import minutes_by_source
from habits.models import Habit, HabitStatus
from reports.services.weekly import planned_minutes
from tracking.models import PeriodResult
from tracking.selectors.stats import stats_range
from tracking.selectors.views import daily_compliance, load, period_progress, summary_of
from tracking.services.evaluation import open_period_progress


def rate(met: int, due: int) -> float | None:
    return round(met / due, 4) if due else None


class Scope:
    """The user, the range and the filtered habits of one dashboard request."""

    def __init__(
        self,
        user: Any,
        period: str = "week",
        anchor: date | None = None,
        category: Any = None,
        kind: str | None = None,
        now: datetime | None = None,
    ) -> None:
        self.user = user
        self.now = now or timezone.now()
        self.today = local_today(user, self.now)
        self.period = period
        self.start, self.end = stats_range(period, anchor or self.today, user.week_start_day)
        qs = Habit.objects.live().filter(user=user, start_date__lte=self.end)
        if category == "none":
            qs = qs.filter(category__isnull=True)
        elif category is not None:
            qs = qs.filter(category_id=category)
        if kind:
            qs = qs.filter(kind=kind)
        self.habits = list(
            qs.select_related("category", "user").order_by("sort_order", "created_at")
        )

    def header(self) -> dict[str, Any]:
        return {"period": self.period, "range_start": self.start, "range_end": self.end}

    @property
    def range_instants(self) -> tuple[datetime, datetime]:
        return (
            local_midnight(self.user, self.start),
            local_midnight(self.user, self.end + timedelta(days=1)),
        )

    def counts(self) -> dict[Any, dict[str, int]]:
        """Closed periods in the range, plus the open one once it is met (as /stats)."""
        out: dict[Any, dict[str, int]] = {
            h.id: {"due": 0, "met": 0, "target": 0} for h in self.habits
        }
        for result in PeriodResult.objects.filter(
            habit__in=self.habits, period_start__gte=self.start, period_start__lte=self.end
        ):
            bucket = out[result.habit_id]
            bucket["due"] += 1
            bucket["met"] += int(result.met_minimum)
            bucket["target"] += int(result.met_target)
        for habit in self.habits:
            if habit.kind != "positive":
                continue
            current = open_period_progress(habit, self.today)
            if current is None:
                continue
            period, outcome = current
            if (
                outcome is not None
                and outcome.met_minimum
                and self.start <= period.start <= self.end
            ):
                bucket = out[habit.id]
                bucket["due"] += 1
                bucket["met"] += 1
                bucket["target"] += int(outcome.met_target)
        return out

    def at_risk(self) -> dict[Any, bool]:
        loaded = load(self.habits, self.today - timedelta(days=6), self.today)
        return {
            h.id: bool(
                h.start_date <= self.today
                and period_progress(loaded[h.id], self.today, self.today, self.now)["at_risk"]
            )
            for h in self.habits
        }


def summary(scope: Scope) -> dict[str, Any]:
    from gamification.models import CoinTransaction

    counts = scope.counts()
    due = sum(c["due"] for c in counts.values())
    met = sum(c["met"] for c in counts.values())
    streaks = [h for h in scope.habits if h.current_streak > 0]
    longest = max(streaks, key=lambda h: h.current_streak, default=None)
    net = (
        CoinTransaction.objects.filter(
            user=scope.user,
            habit__in=scope.habits,
            period_start__range=(scope.start, scope.end),
        )
        .exclude(reason="streak_freeze_purchase")
        .aggregate(total=Sum("amount"))["total"]
    )
    minutes = minutes_by_source([h.id for h in scope.habits], *scope.range_instants)
    return {
        **scope.header(),
        "compliance_rate": rate(met, due),
        "periods_due": due,
        "periods_met": met,
        "periods_met_target": sum(c["target"] for c in counts.values()),
        "habits_active": sum(1 for h in scope.habits if h.status == HabitStatus.ACTIVE),
        "habits_at_risk": sum(scope.at_risk().values()),
        "longest_current_streak": (
            {
                "habit": longest.id,
                "title": longest.title,
                "streak": longest.current_streak,
                "frequency": longest.frequency,
            }
            if longest
            else None
        ),
        "coins_earned": max(int(net or 0), 0),
        "coins_balance": scope.user.coin_balance,
        "focus_minutes": sum(m["timer"] + m["manual"] for m in minutes.values()),
    }


def habits(scope: Scope) -> dict[str, Any]:
    counts = scope.counts()
    risk = scope.at_risk()
    return {
        **scope.header(),
        "habits": [
            {
                "habit": summary_of(h),
                "compliance_rate": rate(counts[h.id]["met"], counts[h.id]["due"]),
                "periods_due": counts[h.id]["due"],
                "periods_met": counts[h.id]["met"],
                "periods_met_target": counts[h.id]["target"],
                "current_streak": h.current_streak,
                "at_risk": risk[h.id],
            }
            for h in scope.habits
        ],
    }


def _category_key(habit: Habit) -> tuple[Any, str | None, str | None]:
    category = habit.category if habit.category_id else None
    if category is None:
        return None, None, None
    return category.id, category.name, category.color


def categories(scope: Scope) -> dict[str, Any]:
    counts = scope.counts()
    groups: dict[Any, dict[str, Any]] = {}
    for habit in scope.habits:
        key, name, color = _category_key(habit)
        group = groups.setdefault(
            key, {"category": key, "name": name, "color": color, "periods_due": 0, "periods_met": 0}
        )
        group["periods_due"] += counts[habit.id]["due"]
        group["periods_met"] += counts[habit.id]["met"]
    rows = sorted(groups.values(), key=lambda g: (g["name"] is None, (g["name"] or "").lower()))
    for row in rows:
        row["compliance_rate"] = rate(row["periods_met"], row["periods_due"])
    return {**scope.header(), "categories": rows}


def trend(scope: Scope) -> dict[str, Any]:
    wsd = scope.user.week_start_day
    first = week_start(scope.start, wsd)
    weeks: dict[date, dict[str, Any]] = {}
    cursor = first
    while cursor <= scope.end:
        weeks[cursor] = {
            "week_start": cursor,
            "week_number": week_number(cursor),
            "periods_due": 0,
            "periods_met": 0,
        }
        cursor += timedelta(days=7)
    for result in PeriodResult.objects.filter(
        habit__in=scope.habits, period_end__gte=first, period_end__lte=scope.end + timedelta(days=6)
    ):
        bucket = weeks.get(week_start(result.period_end, wsd))
        if bucket is None:
            continue
        bucket["periods_due"] += 1
        bucket["periods_met"] += int(result.met_minimum)
    rows = list(weeks.values())
    for row in rows:
        row["compliance_rate"] = rate(row["periods_met"], row["periods_due"])
    return {**scope.header(), "weeks": rows}


def level(value: float | None) -> int:
    if not value:
        return 0
    if value < 0.25:
        return 1
    if value < 0.5:
        return 2
    if value < 1:
        return 3
    return 4


def heatmap(scope: Scope, year: int) -> dict[str, Any]:
    days = daily_compliance(
        scope.user, date(year, 1, 1), date(year, 12, 31), scope.habits, scope.now
    )
    return {
        "year": year,
        "days": [
            {
                "date": d["date"],
                "due": d["due"],
                "met": d["met"],
                "completion_rate": d["completion_rate"],
                "level": level(d["completion_rate"]),
            }
            for d in days
        ],
    }


def planned_vs_logged(scope: Scope) -> dict[str, Any]:
    tracked = [h for h in scope.habits if h.is_session_tracked]
    start, end = scope.range_instants
    minutes = minutes_by_source([h.id for h in tracked], start, end)
    planned = planned_minutes(
        scope.user, [h.calendar_series_id for h in tracked if h.calendar_series_id], start, end
    )
    rows: list[dict[str, Any]] = [
        {
            "habit": summary_of(h),
            "planned_minutes": planned.get(h.calendar_series_id, 0),
            "timer_minutes": minutes.get(h.id, {}).get("timer", 0),
            "manual_minutes": minutes.get(h.id, {}).get("manual", 0),
        }
        for h in tracked
    ]
    total = {
        name: sum(row[name] for row in rows)
        for name in ("planned_minutes", "timer_minutes", "manual_minutes")
    }
    return {**scope.header(), "total": total, "habits": rows}


def focus(scope: Scope) -> dict[str, Any]:
    tracked = [h for h in scope.habits if h.is_session_tracked]
    minutes = minutes_by_source([h.id for h in tracked], *scope.range_instants)
    by_habit: list[dict[str, Any]] = []
    by_category: dict[Any, dict[str, Any]] = {}
    for habit in tracked:
        spent = minutes.get(habit.id, {})
        total = spent.get("timer", 0) + spent.get("manual", 0)
        by_habit.append(
            {"habit": summary_of(habit), "minutes": total, "sessions": spent.get("sessions", 0)}
        )
        key, name, color = _category_key(habit)
        group = by_category.setdefault(
            key, {"category": key, "name": name, "color": color, "minutes": 0}
        )
        group["minutes"] += total
    by_habit.sort(key=lambda row: -row["minutes"])
    groups = sorted(by_category.values(), key=lambda g: -g["minutes"])
    return {**scope.header(), "by_habit": by_habit, "by_category": groups}
