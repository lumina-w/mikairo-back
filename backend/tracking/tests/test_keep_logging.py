"""Archived habits and `keep_logging` (R8, owner decision of 10-11-2026)."""

from datetime import timedelta
from decimal import Decimal

import pytest

from core.time import local_today
from gamification.models import CoinTransaction
from habits.models import Habit, HabitPause, HabitStatus
from habits.services.habits import archive_habit, unarchive_habit, update_habit
from habits.services.pauses import paused_checker, sync_pause
from tracking.models import Milestone, PeriodResult
from tracking.selectors.views import month_view
from tracking.services.evaluation import evaluate_habit
from tracking.tests.helpers import log, make_habit
from tracking.tests.test_logs_api import URL as LOGS
from tracking.tests.test_logs_api import payload
from tracking.tests.test_sync import log_op, push

pytestmark = pytest.mark.django_db
HABITS = "/api/v1/habits"


@pytest.fixture
def today(user):
    return local_today(user)


@pytest.fixture
def water(user, today):
    return make_habit(user, today - timedelta(days=10), minimum=Decimal("1.5"))


def logging_off(client, habit):
    client.post(f"{HABITS}/{habit.id}/archive")
    response = client.patch(f"{HABITS}/{habit.id}", {"keep_logging": False}, format="json")
    assert response.status_code == 200 and response.json()["keep_logging"] is False
    habit.refresh_from_db()
    return habit


class TestRefusals:
    def test_r8_new_log_is_refused_with_habit_logging_off(self, auth_client, water, today):
        logging_off(auth_client, water)
        response = auth_client.post(LOGS, payload(water, today, value=2))
        assert response.status_code == 422
        assert response.json()["code"] == "habit_logging_off"

    def test_r8_sync_push_rejects_the_item(self, auth_client, water, today):
        logging_off(auth_client, water)
        body = push(auth_client, [log_op(water, today, 2)]).json()
        assert body["results"][0]["status"] == "rejected"
        assert body["results"][0]["code"] == "habit_logging_off"

    def test_r8_archived_habit_keeps_logging_by_default(self, auth_client, water, today):
        auth_client.post(f"{HABITS}/{water.id}/archive")
        assert auth_client.post(LOGS, payload(water, today, value=2)).status_code == 201
        assert not HabitPause.objects.filter(habit=water).exists()

    def test_r8_active_habit_ignores_keep_logging_false(self, auth_client, water, today):
        response = auth_client.patch(f"{HABITS}/{water.id}", {"keep_logging": False}, format="json")
        assert response.status_code == 200 and response.json()["keep_logging"] is False
        assert auth_client.post(LOGS, payload(water, today, value=2)).status_code == 201
        assert not HabitPause.objects.filter(habit=water).exists()

    def test_r8_turning_it_back_on_accepts_logs_again(self, auth_client, water, today):
        logging_off(auth_client, water)
        auth_client.patch(f"{HABITS}/{water.id}", {"keep_logging": True}, format="json")
        assert auth_client.post(LOGS, payload(water, today, value=2)).status_code == 201


class TestPausedEvaluation:
    def test_r8_paused_days_are_skipped_and_the_streak_is_not_broken(self, user, water, today):
        for n in range(10, 5, -1):
            log(water, today - timedelta(days=n), 2)
        log(water, today - timedelta(days=1), 2)
        HabitPause.objects.create(
            user=user,
            habit=water,
            starts_on=today - timedelta(days=5),
            ends_on=today - timedelta(days=1),
        )
        water = evaluate_habit(water)
        stored = set(
            PeriodResult.objects.filter(habit=water).values_list("period_start", flat=True)
        )
        assert stored == {today - timedelta(days=n) for n in (10, 9, 8, 7, 6, 1)}
        assert water.current_streak == 6
        # Coins only for the evaluated periods (R18): 5 per met minimum.
        user.refresh_from_db()
        assert user.coin_balance == 6 * 5
        # Paused days do not count toward a milestone (R9): 6 days, not 10.
        assert not Milestone.objects.filter(habit=water).exists()

    def test_r8_a_late_log_on_a_paused_day_is_never_evaluated(self, user, water, today):
        paused_day = today - timedelta(days=3)
        HabitPause.objects.create(
            user=user, habit=water, starts_on=paused_day, ends_on=today - timedelta(days=2)
        )
        evaluate_habit(water)
        log(water, paused_day, 2)
        evaluate_habit(water)
        assert not PeriodResult.objects.filter(habit=water, period_start=paused_day).exists()
        assert not CoinTransaction.objects.filter(user=user, period_start=paused_day).exists()

    def test_r8_an_open_pause_skips_today_too(self, user, water, today):
        log(water, today - timedelta(days=1), 2)
        log(water, today, 2)
        evaluate_habit(water)
        assert evaluate_habit(water).current_streak == 2
        HabitPause.objects.create(user=user, habit=water, starts_on=today)
        assert evaluate_habit(water).current_streak == 1

    def test_r8_weekly_period_touching_a_pause_is_skipped_whole(self, user, today):
        weekly = make_habit(
            user, today - timedelta(days=40), frequency="weekly", times_per_period=3
        )
        HabitPause.objects.create(
            user=user,
            habit=weekly,
            starts_on=today - timedelta(days=20),
            ends_on=today - timedelta(days=19),
        )
        evaluate_habit(weekly)
        paused = paused_checker([(today - timedelta(days=20), today - timedelta(days=19))])
        for result in PeriodResult.objects.filter(habit=weekly):
            days = (result.period_end - result.period_start).days + 1
            assert not any(paused(result.period_start + timedelta(days=i)) for i in range(days))

    def test_r8_calendar_shows_paused_days_as_not_due(self, user, water, today):
        day = today - timedelta(days=2)
        HabitPause.objects.create(
            user=user, habit=water, starts_on=day, ends_on=today - timedelta(days=1)
        )
        days = month_view(user, day.year, day.month)["days"]
        cell = next(d for d in days if d["date"] == day)
        assert cell["due"] == 0 and cell["completion_rate"] is None


class TestPauseLifecycle:
    def test_r8_archive_with_logging_off_opens_and_unarchive_closes(self, user, water, today):
        Habit.objects.filter(id=water.id).update(keep_logging=False)
        water.refresh_from_db()
        archive_habit(water)
        pause = HabitPause.objects.get(habit=water)
        assert (pause.starts_on, pause.ends_on) == (today, None)
        unarchive_habit(water)
        # Paused and resumed on the same local day: nothing to skip.
        assert not HabitPause.objects.filter(habit=water).exists()

    def test_r8_resuming_on_a_later_day_keeps_the_range(self, user, water, today):
        logged_off = water
        logged_off.status, logged_off.keep_logging = HabitStatus.ARCHIVED, False
        logged_off.save()
        sync_pause(logged_off, today - timedelta(days=4))
        logged_off.keep_logging = True
        logged_off.save()
        sync_pause(logged_off, today)
        pause = HabitPause.objects.get(habit=water)
        assert (pause.starts_on, pause.ends_on) == (today - timedelta(days=4), today)
        # The next pause is a new row; the closed range stays.
        update_habit(logged_off, {"keep_logging": False})
        assert HabitPause.objects.filter(habit=water).count() == 2

    def test_r8_automatic_archive_with_logging_off_opens_a_pause(self, user, today):
        habit = make_habit(user, today - timedelta(days=31), minimum=Decimal("1"))
        Habit.objects.filter(id=habit.id).update(keep_logging=False)
        for n in range(1, 31):
            log(habit, today - timedelta(days=n), 1)
        habit = evaluate_habit(habit)
        assert (habit.status, habit.archived_reason) == ("archived", "auto_consolidated")
        assert HabitPause.objects.get(habit=habit).starts_on == today
