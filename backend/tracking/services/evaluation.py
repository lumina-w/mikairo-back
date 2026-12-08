"""Period evaluation, streaks, automatic archive and milestones (R2 to R9).

`evaluate_habit` recomputes every closed period of one habit from its logs
and its configuration versions, so a retroactive edit, a late job run or a
second run all converge on the same rows (idempotent). The open period is
never stored; `open_period_progress` computes it on demand.
"""

from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import partial
from typing import Any

from django.db import transaction
from django.utils import timezone

from core import registry
from core.enums import MILESTONE_THRESHOLDS, HabitKind
from core.models import lock_change_seq
from core.periods import is_due, period_from
from core.time import local_today
from habits.models import ArchivedReason, Habit, HabitConfigVersion, HabitStatus
from habits.services.pauses import paused_checker, paused_ranges, sync_pause
from tracking.models import HabitLog, Milestone, NegativeStatus, PeriodResult
from tracking.signals import (
    habit_consolidated,
    milestone_achieved,
    milestone_revoked,
    period_evaluated,
    user_evaluated,
)

ZERO = Decimal("0")
CONSOLIDATION_PERIODS = 30


@dataclass(frozen=True)
class Period:
    start: date
    end: date
    version: HabitConfigVersion


@dataclass
class Outcome:
    total_value: Decimal
    qualifying_days: int | None
    met_minimum: bool
    met_target: bool
    required_days: int | None = None


def _versions(habit: Habit) -> list[HabitConfigVersion]:
    return list(HabitConfigVersion.objects.filter(habit=habit).order_by("effective_from"))


def _version_at(versions: list[HabitConfigVersion], day: date) -> HabitConfigVersion:
    current = versions[0]
    for version in versions:
        if version.effective_from <= day:
            current = version
    return current


def plan_periods(
    habit: Habit,
    versions: list[HabitConfigVersion],
    stored: list[PeriodResult],
    through: date,
) -> Iterator[Period]:
    """Periods from the habit's start to the one containing `through`.

    Stored results keep their bounds (R12: a week start change never moves a
    closed period); new periods follow the current week start day and are cut
    where a later configuration version begins (R6).
    """
    wsd = habit.user.week_start_day
    by_start = {r.period_start: r for r in stored}
    cursor = versions[0].effective_from
    while cursor <= through:
        version = _version_at(versions, cursor)
        if cursor in by_start:
            result = by_start[cursor]
            start, end = result.period_start, result.period_end
        else:
            start, end = period_from(version.frequency, cursor, wsd)
            later = [v.effective_from for v in versions if start < v.effective_from <= end]
            if later:
                end = min(later) - timedelta(days=1)
        yield Period(start, end, version)
        cursor = end + timedelta(days=1)


def _day_values(habit: Habit, start: date, end: date) -> tuple[dict[date, Decimal], set[date]]:
    values: dict[date, Decimal] = defaultdict(lambda: ZERO)
    relapses: set[date] = set()
    if habit.is_session_tracked:
        provider = registry.session_value_provider()
        if provider is not None:
            for day, value in provider(habit, start, end).items():
                values[day] += Decimal(value)
        return values, relapses
    logs = HabitLog.objects.live().filter(habit=habit, local_date__range=(start, end))
    for log in logs.only("local_date", "value", "negative_status"):
        if log.negative_status == NegativeStatus.RELAPSE:
            relapses.add(log.local_date)
        elif log.value is not None:
            values[log.local_date] += log.value
    return values, relapses


def evaluate_period(
    habit: Habit,
    period: Period,
    values: dict[date, Decimal],
    relapses: set[date],
    paused: Callable[[date], bool] | None = None,
) -> Outcome | None:
    """R3, R4. None when nothing in the period was due, or when the period
    touches a paused range of an archived habit with logging off (R8): it is
    skipped whole, like a period with no due day, so it neither counts nor
    breaks the streak."""
    v = period.version
    days = [period.start + timedelta(days=i) for i in range((period.end - period.start).days + 1)]
    days = [d for d in days if d >= habit.start_date]
    if v.frequency == "daily":
        days = [d for d in days if is_due(v.frequency, v.schedule_days, d)]
    if not days:
        return None
    if paused is not None and any(paused(d) for d in days):
        return None
    if habit.kind == HabitKind.NEGATIVE:
        relapse_days = sum(1 for d in days if d in relapses)
        return Outcome(Decimal(relapse_days), len(days) - relapse_days, relapse_days == 0, False)
    day_values = [values.get(d, ZERO) for d in days]
    total = sum(day_values, ZERO)
    minimum = v.minimum or ZERO
    if v.times_per_period:
        qualifying = sum(1 for value in day_values if value >= minimum)
        at_target = sum(1 for value in day_values if v.target is not None and value >= v.target)
        return Outcome(
            total,
            qualifying,
            qualifying >= v.times_per_period,
            v.target is not None and at_target >= v.times_per_period,
            required_days=v.times_per_period,
        )
    return Outcome(total, None, total >= minimum, v.target is not None and total >= v.target)


def _snapshot(result: PeriodResult) -> dict[str, bool]:
    return {
        "met_minimum": result.met_minimum,
        "met_target": result.met_target,
        "protected_by_freeze": result.protected_by_freeze,
    }


@transaction.atomic
def evaluate_habit(habit: Habit, now: datetime | None = None) -> Habit:
    """Recompute closed periods, streaks, R8 and R9 for one habit."""
    lock_change_seq()  # before the row lock (ADR 0013, lock order)
    habit = Habit.objects.select_for_update(of=("self",)).select_related("user").get(id=habit.id)
    now = now or timezone.now()
    today = local_today(habit.user, now)
    versions = _versions(habit)
    stored = list(PeriodResult.objects.filter(habit=habit).order_by("period_start"))
    stored_by_start = {r.period_start: r for r in stored}
    periods = list(plan_periods(habit, versions, stored, today))
    if not periods:
        return habit
    values, relapses = _day_values(habit, periods[0].start, periods[-1].end)
    paused = paused_checker(paused_ranges(habit))

    closed = [p for p in periods if p.end < today]
    results: list[PeriodResult] = []
    for period in closed:
        outcome = evaluate_period(habit, period, values, relapses, paused)
        result = stored_by_start.get(period.start)
        if outcome is None:
            if result is not None:
                result.delete()
            continue
        fields = {
            "period_end": period.end,
            "config_version": period.version,
            "total_value": outcome.total_value,
            "qualifying_days": outcome.qualifying_days,
            "met_minimum": outcome.met_minimum,
            "met_target": outcome.met_target,
        }
        if result is None:
            result = PeriodResult(
                user=habit.user, habit=habit, period_start=period.start, evaluated_at=now, **fields
            )
            result.save()
            period_evaluated.send(PeriodResult, result=result, previous=None)
        elif any(getattr(result, k) != val for k, val in fields.items()):
            previous = _snapshot(result)
            for key, val in fields.items():
                setattr(result, key, val)
            result.evaluated_at = now
            result.save()
            period_evaluated.send(PeriodResult, result=result, previous=previous)
        results.append(result)

    runs = _apply_streaks(results)
    open_met = False
    if periods[-1].end >= today:
        outcome = evaluate_period(habit, periods[-1], values, relapses, paused)
        open_met = bool(outcome and outcome.met_minimum and habit.kind == HabitKind.POSITIVE)
    closed_streak = results[-1].streak_after if results else 0
    habit.current_streak = closed_streak + (1 if open_met else 0)
    habit.best_streak = max([habit.current_streak, *(r.streak_after for r in results)], default=0)
    _apply_consolidation(habit, results)
    habit.save()
    if habit.logging_off:
        sync_pause(habit, today)  # an automatic archive with logging already off
    _apply_milestones(habit, runs, now, paused)
    return habit


def _apply_streaks(results: list[PeriodResult]) -> list[tuple[date, date]]:
    """R5. Returns the streak runs as (first period start, last period end)."""
    runs: list[tuple[date, date]] = []
    streak = 0
    run_start: date | None = None
    for result in results:
        if result.met_minimum or result.protected_by_freeze:
            if streak == 0:
                run_start = result.period_start
            streak += 1
            if run_start is not None:
                if runs and runs[-1][0] == run_start:
                    runs[-1] = (run_start, result.period_end)
                else:
                    runs.append((run_start, result.period_end))
        else:
            streak = 0
            run_start = None
        if result.streak_after != streak:
            result.streak_after = streak
            result.save(update_fields=["streak_after", "updated_at"])
    return runs


def _apply_consolidation(habit: Habit, results: list[PeriodResult]) -> None:
    """R8: 30 consecutive met periods archive the habit; frozen periods are neutral."""
    count = 0
    reached = False
    for result in results:
        if habit.consolidation_from and result.period_start < habit.consolidation_from:
            continue
        if result.met_minimum:
            count += 1
            reached = reached or count >= CONSOLIDATION_PERIODS
        elif not result.protected_by_freeze:
            count = 0
    habit.consecutive_met_periods = count
    if reached and habit.status == HabitStatus.ACTIVE:
        habit.status = HabitStatus.ARCHIVED
        habit.archived_at = timezone.now()
        habit.archived_reason = ArchivedReason.AUTO_CONSOLIDATED
        transaction.on_commit(partial(habit_consolidated.send, Habit, habit=habit))


def _apply_milestones(
    habit: Habit,
    runs: list[tuple[date, date]],
    now: datetime,
    paused: Callable[[date], bool] | None = None,
) -> None:
    """R9: one milestone per threshold and streak; broken streaks revoke them.
    Paused days (R8) inside a run do not count toward a threshold."""
    valid: set[tuple[int, date]] = set()
    for start, end in runs:
        covered = (end - start).days + 1
        if paused is not None:
            covered -= sum(1 for i in range(covered) if paused(start + timedelta(days=i)))
        valid.update((t, start) for t in MILESTONE_THRESHOLDS if covered >= t)
    existing = {
        (m.threshold_days, m.streak_started_on): m for m in Milestone.objects.filter(habit=habit)
    }
    for key in sorted(valid - set(existing)):
        milestone = Milestone.objects.create(
            user=habit.user,
            habit=habit,
            threshold_days=key[0],
            streak_started_on=key[1],
            achieved_at=now,
        )
        transaction.on_commit(partial(milestone_achieved.send, Milestone, milestone=milestone))
    for key, milestone in existing.items():
        if key in valid and milestone.revoked_at is not None:
            milestone.revoked_at = None
            milestone.save(update_fields=["revoked_at", "updated_at"])
        elif key not in valid and milestone.revoked_at is None:
            milestone.revoked_at = now
            milestone.save(update_fields=["revoked_at", "updated_at"])
            transaction.on_commit(partial(milestone_revoked.send, Milestone, milestone=milestone))


def open_period_progress(
    habit: Habit, today: date | None = None
) -> tuple[Period, Outcome | None] | None:
    """The period containing today and its progress so far (never stored)."""
    today = today or local_today(habit.user)
    versions = _versions(habit)
    stored = list(PeriodResult.objects.filter(habit=habit).order_by("period_start"))
    periods = list(plan_periods(habit, versions, stored, today))
    if not periods or periods[-1].end < today:
        return None
    current = periods[-1]
    values, relapses = _day_values(habit, current.start, current.end)
    paused = paused_checker(paused_ranges(habit))
    return current, evaluate_period(habit, current, values, relapses, paused)


def evaluate_user(user: Any, now: datetime | None = None) -> int:
    """Hourly job entry: apply due configuration versions and evaluate every habit."""
    from habits.services.habits import apply_due_configs

    now = now or timezone.now()
    apply_due_configs(user, local_today(user, now))
    count = 0
    for habit in Habit.objects.live().filter(user=user):
        evaluate_habit(habit, now)
        count += 1
    user.last_period_evaluation_at = now
    user.save(update_fields=["last_period_evaluation_at", "updated_at"])
    user_evaluated.send(type(user), user=user, now=now)
    return count


# Public names for the read side (tracking.selectors.views).
versions_of = _versions
version_on = _version_at
day_values = _day_values
