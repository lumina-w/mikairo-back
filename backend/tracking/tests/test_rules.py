"""Business rules R2 to R9 (mikairo-docs/docs/product/business-rules.md)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from core.periods import period_bounds, period_from, week_number
from habits.models import HabitConfigVersion, HabitStatus
from habits.services.habits import unarchive_habit
from tracking.models import Milestone, PeriodResult
from tracking.services.evaluation import evaluate_habit, open_period_progress
from tracking.signals import habit_consolidated, milestone_achieved, period_evaluated
from tracking.tests.helpers import NOW, TODAY, days_before, log, make_habit

pytestmark = pytest.mark.django_db


def results(habit):
    return list(PeriodResult.objects.filter(habit=habit).order_by("period_start"))


class TestR2Periods:
    @pytest.mark.parametrize(
        ("wsd", "expected"),
        [
            (0, (date(2026, 11, 9), date(2026, 11, 15))),
            (6, (date(2026, 11, 8), date(2026, 11, 14))),
        ],
    )
    def test_r2_week_follows_the_week_start_day(self, wsd, expected):
        assert period_bounds("weekly", date(2026, 11, 11), wsd) == expected

    def test_r2_month_is_the_calendar_month(self):
        assert period_bounds("monthly", date(2028, 2, 10), 0) == (
            date(2028, 2, 1),
            date(2028, 2, 29),
        )

    def test_r12_week_number_uses_the_fourth_day(self):
        assert week_number(date(2026, 11, 9)) == 46
        assert week_number(date(2026, 11, 8)) == 46  # Sunday start, Wednesday 11 is week 46

    def test_r12_a_period_starting_mid_week_is_cut(self):
        assert period_from("weekly", date(2026, 11, 11), 0) == (
            date(2026, 11, 11),
            date(2026, 11, 15),
        )

    def test_r2_daily_schedule_days_skip_not_due_days(self, user):
        # Mon, Wed, Fri only; nothing logged: only due days produce results.
        habit = make_habit(user, days_before(7), schedule_days=[1, 3, 5])
        evaluate_habit(habit, NOW)
        assert [r.period_start.isoweekday() for r in results(habit)] == [1, 3, 5]


class TestR3Positive:
    def test_r3_sum_meets_minimum_but_not_target(self, user):
        habit = make_habit(user, days_before(1), minimum=Decimal("1.5"), target=Decimal("2"))
        for value in ("0.5", "0.7", "0.4"):
            log(habit, days_before(1), value)
        evaluate_habit(habit, NOW)
        (result,) = results(habit)
        assert result.total_value == Decimal("1.6")
        assert result.met_minimum and not result.met_target

    def test_r3_zero_is_allowed_and_never_meets(self, user):
        habit = make_habit(user, days_before(1))
        log(habit, days_before(1), 0)
        evaluate_habit(habit, NOW)
        assert not results(habit)[0].met_minimum

    def test_r3_times_per_period_counts_qualifying_days(self, user):
        # Week of 2 to 8 November; runs of 25, 15, 30 and 40 minutes, minimum 20.
        habit = make_habit(
            user,
            date(2026, 11, 2),
            unit="minutes",
            minimum=Decimal("20"),
            frequency="weekly",
            times_per_period=3,
        )
        for day, value in ((2, 25), (3, 15), (5, 30), (7, 40)):
            log(habit, date(2026, 11, day), value)
        evaluate_habit(habit, NOW)
        (result,) = results(habit)
        assert result.qualifying_days == 3 and result.met_minimum and not result.met_target

    def test_r3_check_unit_counts_checkins(self, user):
        habit = make_habit(
            user, days_before(1), unit="check", minimum=Decimal("2"), checkins_per_day=2
        )
        log(habit, days_before(1), checkin_index=1)
        evaluate_habit(habit, NOW)
        assert not results(habit)[0].met_minimum
        log(habit, days_before(1), checkin_index=2)
        evaluate_habit(habit, NOW)
        assert results(habit)[0].met_minimum

    def test_r3_open_period_is_not_stored(self, user):
        habit = make_habit(user, TODAY)
        log(habit, TODAY, 2)
        evaluate_habit(habit, NOW)
        assert results(habit) == []
        period, outcome = open_period_progress(habit, TODAY)
        assert period.start == TODAY and outcome.met_minimum


class TestR4Negative:
    def test_r4_days_without_logs_are_clean(self, user):
        habit = make_habit(user, days_before(3), kind="negative")
        evaluate_habit(habit, NOW)
        assert all(r.met_minimum for r in results(habit))
        habit.refresh_from_db()
        assert habit.current_streak == 3

    def test_r4_relapse_breaks_the_streak(self, user):
        habit = make_habit(user, days_before(3), kind="negative")
        log(habit, days_before(2), negative_status="relapse")
        evaluate_habit(habit, NOW)
        assert [r.met_minimum for r in results(habit)] == [True, False, True]
        habit.refresh_from_db()
        assert habit.current_streak == 1

    def test_r4_weekly_negative_counts_clean_days(self, user):
        habit = make_habit(user, date(2026, 11, 2), kind="negative", frequency="weekly")
        log(habit, date(2026, 11, 4), negative_status="relapse")
        evaluate_habit(habit, NOW)
        (result,) = results(habit)
        assert (result.qualifying_days, result.total_value, result.met_minimum) == (
            6,
            Decimal("1"),
            False,
        )


class TestR5Streaks:
    def test_r5_counts_consecutive_met_periods_and_the_met_open_period(self, user):
        habit = make_habit(user, days_before(3))
        for n in (3, 2, 1, 0):
            log(habit, days_before(n), 2)
        evaluate_habit(habit, NOW)
        habit.refresh_from_db()
        assert [r.streak_after for r in results(habit)] == [1, 2, 3]
        assert (habit.current_streak, habit.best_streak) == (4, 4)

    def test_r5_a_missed_period_resets(self, user):
        habit = make_habit(user, days_before(3))
        log(habit, days_before(3), 2)
        log(habit, days_before(1), 2)
        evaluate_habit(habit, NOW)
        assert [r.streak_after for r in results(habit)] == [1, 0, 1]

    def test_r5_protected_period_keeps_the_streak(self, user):
        habit = make_habit(user, days_before(3))
        log(habit, days_before(3), 2)
        log(habit, days_before(1), 2)
        evaluate_habit(habit, NOW)
        PeriodResult.objects.filter(habit=habit, period_start=days_before(2)).update(
            protected_by_freeze=True
        )
        evaluate_habit(habit, NOW)
        assert [r.streak_after for r in results(habit)] == [1, 2, 3]

    def test_r5_retroactive_edit_recomputes(self, user):
        habit = make_habit(user, days_before(3))
        for n in (3, 2, 1):
            log(habit, days_before(n), 2)
        evaluate_habit(habit, NOW)
        middle = log(habit, days_before(2), 0)
        habit.logs.filter(local_date=days_before(2)).exclude(id=middle.id).update(is_deleted=True)
        evaluate_habit(habit, NOW)
        assert [r.streak_after for r in results(habit)] == [1, 0, 1]


class TestR6ConfigVersions:
    def test_r6_each_period_uses_its_version(self, user):
        habit = make_habit(user, days_before(3), minimum=Decimal("1"))
        HabitConfigVersion.objects.create(
            user=user,
            habit=habit,
            effective_from=days_before(1),
            **{**habit.rule_values(), "minimum": Decimal("3")},
        )
        for n in (3, 2, 1):
            log(habit, days_before(n), 2)
        evaluate_habit(habit, NOW)
        assert [r.met_minimum for r in results(habit)] == [True, True, False]
        assert results(habit)[-1].config_version.minimum == Decimal("3")

    def test_r6_frequency_change_starts_on_the_new_boundary(self, user):
        habit = make_habit(user, date(2026, 10, 28))  # daily from Wednesday 28 October
        HabitConfigVersion.objects.create(
            user=user,
            habit=habit,
            effective_from=date(2026, 11, 2),
            **{**habit.rule_values(), "frequency": "weekly"},
        )
        evaluate_habit(habit, NOW)
        bounds = [(r.period_start, r.period_end) for r in results(habit)]
        assert bounds[-1] == (date(2026, 11, 2), date(2026, 11, 8))
        assert len(bounds) == 6  # 28 Oct to 1 Nov daily, then one week

    def test_r12_week_start_change_keeps_closed_periods(self, user):
        habit = make_habit(user, date(2026, 10, 26), frequency="weekly", minimum=Decimal("1"))
        evaluate_habit(habit, NOW)
        before = [(r.period_start, r.period_end) for r in results(habit)]
        user.week_start_day = 6  # Sunday
        user.save()
        evaluate_habit(habit, NOW)
        assert [(r.period_start, r.period_end) for r in results(habit)] == before


class TestR8Consolidation:
    def test_r8_thirty_met_periods_archive_and_notify(self, user):
        habit = make_habit(user, days_before(30))
        for n in range(1, 31):
            log(habit, days_before(n), 2)
        received = []

        def handler(sender, habit, **kw):
            received.append(habit.id)

        habit_consolidated.connect(handler)
        try:
            with pytest.MonkeyPatch.context() as mp:
                mp.setattr("django.db.transaction.on_commit", lambda func, **kw: func())
                evaluate_habit(habit, NOW)
        finally:
            habit_consolidated.disconnect(handler)
        habit.refresh_from_db()
        assert habit.status == HabitStatus.ARCHIVED
        assert habit.archived_reason == "auto_consolidated"
        assert received == [habit.id]

    def test_r8_frozen_periods_neither_break_nor_count(self, user):
        habit = make_habit(user, days_before(31))
        for n in range(1, 32):
            if n != 10:
                log(habit, days_before(n), 2)
        evaluate_habit(habit, NOW)
        PeriodResult.objects.filter(habit=habit, period_start=days_before(10)).update(
            protected_by_freeze=True
        )
        evaluate_habit(habit, NOW)
        habit.refresh_from_db()
        assert habit.consecutive_met_periods == 30
        assert habit.status == HabitStatus.ARCHIVED

    def test_r8_unarchive_counts_again_from_today(self, user):
        habit = make_habit(user, days_before(30))
        for n in range(1, 31):
            log(habit, days_before(n), 2)
        evaluate_habit(habit, NOW)
        habit.refresh_from_db()
        assert habit.status == HabitStatus.ARCHIVED
        unarchive_habit(habit)
        evaluate_habit(habit, NOW)
        habit.refresh_from_db()
        assert habit.status == HabitStatus.ACTIVE and habit.consecutive_met_periods == 0

    def test_r8_archived_habit_is_still_evaluated(self, user):
        habit = make_habit(user, days_before(2))
        habit.status = HabitStatus.ARCHIVED
        habit.save()
        log(habit, days_before(1), 2)
        evaluate_habit(habit, NOW)
        assert len(results(habit)) == 2


class TestR9Milestones:
    def test_r9_seven_days_create_one_milestone(self, user):
        habit = make_habit(user, days_before(7))
        for n in range(1, 8):
            log(habit, days_before(n), 2)
        evaluate_habit(habit, NOW)
        evaluate_habit(habit, NOW)  # idempotent
        assert list(Milestone.objects.values_list("threshold_days", "streak_started_on")) == [
            (7, days_before(7))
        ]

    def test_r9_retroactive_relapse_revokes_and_a_new_streak_earns_again(self, user):
        habit = make_habit(user, days_before(16), kind="negative")
        evaluate_habit(habit, NOW)
        assert (
            Milestone.objects.filter(revoked_at__isnull=True)
            .values_list("threshold_days", flat=True)
            .count()
            == 2
        )
        log(habit, days_before(10), negative_status="relapse")
        evaluate_habit(habit, NOW)
        live = Milestone.objects.filter(revoked_at__isnull=True)
        assert list(live.values_list("threshold_days", "streak_started_on")) == [
            (7, days_before(9))
        ]
        assert Milestone.objects.filter(revoked_at__isnull=False).count() == 2

    def test_r9_achievement_signal(self, user):
        habit = make_habit(user, days_before(7), kind="negative")
        seen = []

        def handler(sender, milestone, **kw):
            seen.append(milestone.threshold_days)

        milestone_achieved.connect(handler)
        try:
            with pytest.MonkeyPatch.context() as mp:
                mp.setattr("django.db.transaction.on_commit", lambda func, **kw: func())
                evaluate_habit(habit, NOW)
        finally:
            milestone_achieved.disconnect(handler)
        assert seen == [7]


class TestEvaluationEvents:
    def test_period_evaluated_reports_the_previous_state(self, user):
        habit = make_habit(user, days_before(1))
        events = []

        def handler(sender, result, previous, **kw):
            events.append((result.met_minimum, previous))

        period_evaluated.connect(handler)
        try:
            evaluate_habit(habit, NOW)
            log(habit, days_before(1), 2)
            evaluate_habit(habit, NOW)
            evaluate_habit(habit, NOW)
        finally:
            period_evaluated.disconnect(handler)
        assert events == [
            (False, None),
            (True, {"met_minimum": False, "met_target": False, "protected_by_freeze": False}),
        ]


class TestTimezone:
    def test_r1_today_follows_the_user_timezone(self, user):
        # 03:00 UTC on 10 November is still 9 November in Bogota.
        late = NOW.replace(day=10, hour=3)
        user.timezone = "America/Bogota"
        user.save()
        habit = make_habit(user, days_before(1))
        evaluate_habit(habit, late)
        assert [r.period_start for r in results(habit)] == [days_before(1)]
        user.timezone = "Asia/Tokyo"  # already 10 November there
        user.save()
        habit.refresh_from_db()
        evaluate_habit(habit, late)
        assert [r.period_start for r in results(habit)] == [days_before(1), TODAY]


def test_soft_deleted_logs_do_not_count(user):
    habit = make_habit(user, days_before(1))
    entry = log(habit, days_before(1), 2)
    entry.is_deleted = True
    entry.save()
    evaluate_habit(habit, NOW)
    assert not results(habit)[0].met_minimum


def test_period_bounds_of_the_first_weekly_period_include_days_before_creation(user):
    habit = make_habit(user, date(2026, 11, 4), frequency="weekly", minimum=Decimal("1"))
    log(habit, date(2026, 11, 5), 1)
    evaluate_habit(habit, NOW)
    (result,) = results(habit)
    assert (result.period_start, result.period_end) == (date(2026, 11, 2), date(2026, 11, 8))
    assert result.met_minimum
    assert TODAY - timedelta(days=1) == date(2026, 11, 8)
