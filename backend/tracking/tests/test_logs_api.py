import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest import mock

import pytest

from core.time import local_today
from habits.models import Habit
from tracking.models import HabitLog, PeriodResult
from tracking.tasks import enqueue_period_evaluations
from tracking.tests.helpers import make_habit

pytestmark = pytest.mark.django_db
URL = "/api/v1/logs"


def payload(habit, day, **extra):
    now = datetime.now(UTC).isoformat()
    data = {
        "id": str(uuid.uuid4()),
        "habit": str(habit.id),
        "local_date": str(day),
        "source": "quick",
        "client_created_at": now,
        "updated_at": now,
    }
    data.update(extra)
    return data


@pytest.fixture
def today(user):
    return local_today(user)


@pytest.fixture
def water(user, today):
    return make_habit(user, today - timedelta(days=5), minimum=Decimal("1.5"))


class TestCreateLog:
    def test_requires_a_session(self, api_client, water, today):
        assert api_client.post(URL, payload(water, today, value=1)).status_code == 401

    def test_create_and_replay_is_idempotent(self, auth_client, water, today):
        data = payload(water, today, value=0.5)
        first = auth_client.post(URL, data)
        second = auth_client.post(URL, data)
        assert (first.status_code, second.status_code) == (201, 200)
        assert first.json()["id"] == second.json()["id"] == data["id"]
        assert HabitLog.objects.count() == 1

    def test_closed_period_is_reevaluated_on_write(self, auth_client, water, today):
        yesterday = today - timedelta(days=1)
        auth_client.post(URL, payload(water, yesterday, value=2))
        result = PeriodResult.objects.get(habit=water, period_start=yesterday)
        assert result.met_minimum

    def test_another_users_id_answers_404(self, auth_client, other_user, water, today):
        theirs = make_habit(other_user, today)
        their_log = HabitLog.objects.create(
            id=uuid.uuid4(),
            user=other_user,
            habit=theirs,
            local_date=today,
            value=1,
            source="manual",
            client_created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        response = auth_client.post(URL, payload(water, today, value=1, id=str(their_log.id)))
        assert response.status_code == 404
        assert auth_client.post(URL, payload(theirs, today, value=1)).status_code == 404

    def test_date_range_follows_r1(self, auth_client, water, today):
        too_late = auth_client.post(URL, payload(water, today + timedelta(days=2), value=1))
        too_early = auth_client.post(
            URL, payload(water, water.start_date - timedelta(days=1), value=1)
        )
        tomorrow = auth_client.post(URL, payload(water, today + timedelta(days=1), value=1))
        assert (too_late.status_code, too_early.status_code, tomorrow.status_code) == (
            400,
            400,
            201,
        )

    def test_negative_values_are_rejected(self, auth_client, water, today):
        response = auth_client.post(URL, payload(water, today, value=-1))
        assert response.status_code == 400 and "value" in response.json()["errors"]

    def test_check_slots(self, auth_client, user, today):
        pills = make_habit(user, today, unit="check", minimum=Decimal("2"), checkins_per_day=2)
        assert auth_client.post(URL, payload(pills, today, checkin_index=1)).status_code == 201
        duplicate = auth_client.post(URL, payload(pills, today, checkin_index=1))
        assert duplicate.status_code == 409 and duplicate.json()["code"] == "checkin_already_logged"
        assert auth_client.post(URL, payload(pills, today, checkin_index=3)).status_code == 400
        assert auth_client.post(URL, payload(pills, today)).status_code == 400
        second = auth_client.post(URL, payload(pills, today, checkin_index=2))
        assert second.status_code == 201 and second.json()["value"] == 1.0

    def test_negative_habit_one_status_per_day(self, auth_client, user, today):
        quit_ = make_habit(user, today, kind="negative")
        assert (
            auth_client.post(URL, payload(quit_, today, negative_status="relapse")).status_code
            == 201
        )
        again = auth_client.post(URL, payload(quit_, today, negative_status="clean"))
        assert again.status_code == 409
        assert auth_client.post(URL, payload(quit_, today, value=1)).status_code == 400

    def test_session_tracked_habits_refuse_logs(self, auth_client, user, today):
        habit = make_habit(user, today, unit="hours", minimum=Decimal("2"))
        Habit.objects.filter(id=habit.id).update(link_type="calendar")
        response = auth_client.post(URL, payload(habit, today, value=1))
        assert (
            response.status_code == 422 and response.json()["code"] == "habit_tracked_by_sessions"
        )

    def test_soft_deleted_habit_answers_404(self, auth_client, water, today):
        Habit.objects.filter(id=water.id).update(deleted_at=datetime.now(UTC))
        assert auth_client.post(URL, payload(water, today, value=1)).status_code == 404

    def test_far_future_updated_at_is_clamped(self, auth_client, water, today):
        future = (datetime.now(UTC) + timedelta(days=3)).isoformat()
        log_id = auth_client.post(URL, payload(water, today, value=1, updated_at=future)).json()[
            "id"
        ]
        assert HabitLog.objects.get(id=log_id).updated_at < datetime.now(UTC) + timedelta(minutes=1)


class TestListUpdateDelete:
    def test_list_requires_a_bounded_range(self, auth_client, water, today):
        assert auth_client.get(URL).status_code == 400
        too_long = auth_client.get(
            URL, {"from": str(today - timedelta(days=400)), "to": str(today)}
        )
        assert too_long.status_code == 400

    def test_list_is_cursor_paginated_and_scoped(self, auth_client, other_user, water, today):
        for n in range(3):
            auth_client.post(URL, payload(water, today - timedelta(days=n), value=1))
        theirs = make_habit(other_user, today)
        HabitLog.objects.create(
            id=uuid.uuid4(),
            user=other_user,
            habit=theirs,
            local_date=today,
            value=1,
            source="manual",
            client_created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        page = auth_client.get(
            URL, {"from": str(today - timedelta(days=7)), "to": str(today), "limit": 2}
        ).json()
        assert set(page) == {"next", "previous", "results"}
        assert len(page["results"]) == 2 and page["next"]
        rest = auth_client.get(page["next"]).json()
        assert len(rest["results"]) == 1
        assert {r["habit"] for r in page["results"] + rest["results"]} == {str(water.id)}

    def test_update_reevaluates_and_detects_staleness(self, auth_client, water, today):
        yesterday = today - timedelta(days=1)
        created = auth_client.post(URL, payload(water, yesterday, value=2)).json()
        auth_client.patch(f"{URL}/{created['id']}", {"value": 0.5})
        assert not PeriodResult.objects.get(habit=water, period_start=yesterday).met_minimum
        stale = auth_client.patch(
            f"{URL}/{created['id']}", {"value": 3, "updated_at": created["updated_at"]}
        )
        assert stale.status_code == 409

    def test_delete_is_a_tombstone(self, auth_client, water, today):
        created = auth_client.post(URL, payload(water, today, value=1)).json()
        assert auth_client.delete(f"{URL}/{created['id']}").status_code == 204
        assert HabitLog.objects.get(id=created["id"]).is_deleted
        listing = auth_client.get(URL, {"from": str(today), "to": str(today)}).json()
        assert listing["results"] == []

    @pytest.mark.parametrize("method", ["patch", "delete"])
    def test_another_users_log_answers_404(self, auth_client, other_user, today, method):
        theirs = make_habit(other_user, today)
        log = HabitLog.objects.create(
            id=uuid.uuid4(),
            user=other_user,
            habit=theirs,
            local_date=today,
            value=1,
            source="manual",
            client_created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        response = getattr(auth_client, method)(
            f"{URL}/{log.id}", {"value": 9} if method == "patch" else None
        )
        assert response.status_code == 404
        log.refresh_from_db()
        assert log.value == 1 and not log.is_deleted


class TestStatsAndHistory:
    def test_stats_for_the_week(self, mid_month, auth_client, water, today):
        for n in range(1, 4):
            auth_client.post(URL, payload(water, today - timedelta(days=n), value=2))
        body = auth_client.get(
            f"/api/v1/habits/{water.id}/stats", {"period": "month", "anchor": str(today)}
        ).json()
        assert body["period"] == "month" and body["range_start"].endswith("-01")
        assert body["periods_met"] >= 3
        assert 0 <= body["compliance_rate"] <= 1
        assert body["current_streak"] >= 3

    def test_history_is_paginated_newest_first(self, auth_client, water, today):
        auth_client.post(URL, payload(water, today - timedelta(days=1), value=2))
        body = auth_client.get(f"/api/v1/habits/{water.id}/history").json()
        starts = [r["period_start"] for r in body["results"]]
        assert starts == sorted(starts, reverse=True)
        first = body["results"][0]
        assert first["config"]["minimum"] == 1.5
        failed = [r for r in body["results"] if not r["met_minimum"]]
        assert all(r["freeze_deadline"] for r in failed)
        assert body["results"][0]["freeze_deadline"] is None

    def test_stats_period_validation(self, auth_client, water):
        assert (
            auth_client.get(f"/api/v1/habits/{water.id}/stats", {"period": "year"}).status_code
            == 400
        )


class TestEvaluationJob:
    def test_enqueues_users_after_their_local_midnight(self, user, other_user):
        user.last_period_evaluation_at = datetime.now(UTC) - timedelta(days=2)
        user.save()
        other_user.last_period_evaluation_at = datetime.now(UTC)
        other_user.save()
        with mock.patch("tracking.tasks.evaluate_user_periods.delay") as delay:
            assert enqueue_period_evaluations() == 1
        delay.assert_called_once_with(str(user.id))

    def test_evaluates_every_live_habit(self, user, water, today):
        from tracking.tasks import evaluate_user_periods

        make_habit(user, today - timedelta(days=2)).delete()
        assert evaluate_user_periods(str(user.id)) == 1
        user.refresh_from_db()
        assert user.last_period_evaluation_at is not None
        assert PeriodResult.objects.filter(habit=water).count() == 5


def test_stats_ranges():
    from datetime import date

    from tracking.selectors.stats import stats_range

    assert stats_range("week", date(2026, 11, 11), 6) == (date(2026, 11, 8), date(2026, 11, 14))
    assert stats_range("quarter", date(2026, 11, 11), 0) == (date(2026, 10, 1), date(2026, 12, 31))
    assert stats_range("month", date(2026, 2, 3), 0) == (date(2026, 2, 1), date(2026, 2, 28))


def test_list_filters_by_habit(auth_client, user, water, today):
    other = make_habit(user, today)
    auth_client.post(URL, payload(water, today, value=1))
    auth_client.post(URL, payload(other, today, value=1))
    page = auth_client.get(
        URL, {"from": str(today), "to": str(today), "habit": str(other.id)}
    ).json()
    assert [r["habit"] for r in page["results"]] == [str(other.id)]


def test_validation_messages_follow_the_account_locale(auth_client, user, water, today):
    user.locale = "es"
    user.save()
    response = auth_client.post(URL, payload(water, today))
    assert response.json()["errors"]["value"][0]["message"] == "Este campo es obligatorio."
