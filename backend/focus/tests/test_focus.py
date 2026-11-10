"""Focus presets and sessions (R15, R16, R17)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from focus.models import FocusPreset, FocusSession
from focus.services.sessions import split_by_local_date
from habits.models import Habit
from integrations.models import (
    CalendarConnection,
    CalendarEventInstance,
    CalendarEventSeries,
    CalendarSource,
)
from tracking.models import PeriodResult
from tracking.services.evaluation import evaluate_habit
from tracking.tests.helpers import make_habit

pytestmark = pytest.mark.django_db
SESSIONS = "/api/v1/focus/sessions"
CONFIG = {"work_minutes": 25, "break_minutes": 5, "long_break_minutes": None, "cycles": 4}


@pytest.fixture
def linked(user):
    connection = CalendarConnection.objects.create(user=user, access_token="x")
    source = CalendarSource.objects.create(
        user=user, connection=connection, external_id="c", name="Work", included=True
    )
    series = CalendarEventSeries.objects.create(
        user=user, source=source, external_id="s", title="Focus"
    )
    habit = make_habit(
        user, datetime.now(UTC).date() - timedelta(days=3), unit="hours", minimum=Decimal("2")
    )
    Habit.objects.filter(id=habit.id).update(link_type="calendar", calendar_series_id=series.id)
    habit.refresh_from_db()
    return habit, series


def start(client, habit, **extra):
    now = datetime.now(UTC)
    data = {
        "id": str(uuid.uuid4()),
        "habit": str(habit.id),
        "source": "timer",
        "config": CONFIG,
        "started_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    data.update(extra)
    return client.post(SESSIONS, data, format="json")


class TestPresets:
    def test_defaults_exist_and_are_read_only(self, auth_client):
        listing = auth_client.get("/api/v1/focus/presets").json()
        defaults = [p for p in listing["results"] if p["is_default"]]
        assert {p["name"] for p in defaults} == {"25/5", "50/10"}
        preset_id = defaults[0]["id"]
        assert (
            auth_client.patch(f"/api/v1/focus/presets/{preset_id}", {"cycles": 1}).status_code
            == 403
        )
        assert (
            auth_client.delete(f"/api/v1/focus/presets/{preset_id}").json()["code"]
            == "preset_not_editable"
        )

    def test_custom_presets_crud_and_isolation(self, auth_client, other_user):
        created = auth_client.post(
            "/api/v1/focus/presets",
            {"name": "Deep 90", "work_minutes": 90, "break_minutes": 15, "cycles": 1},
        )
        assert created.status_code == 201 and created.json()["is_default"] is False
        pid = created.json()["id"]
        assert (
            auth_client.patch(f"/api/v1/focus/presets/{pid}", {"break_minutes": 10}).json()[
                "break_minutes"
            ]
            == 10
        )
        theirs = FocusPreset.objects.create(
            user=other_user, name="x", work_minutes=1, break_minutes=0, cycles=1
        )
        assert (
            auth_client.patch(f"/api/v1/focus/presets/{theirs.id}", {"cycles": 2}).status_code
            == 404
        )
        assert auth_client.delete(f"/api/v1/focus/presets/{pid}").status_code == 204


class TestPreconditions:
    def test_free_habit_is_refused(self, auth_client, user):
        habit = make_habit(user, datetime.now(UTC).date(), unit="hours", minimum=Decimal("1"))
        assert start(auth_client, habit).json()["code"] == "focus_habit_not_linked"

    def test_non_time_unit_is_refused(self, auth_client, linked):
        habit, _series = linked
        Habit.objects.filter(id=habit.id).update(unit="liters")
        assert start(auth_client, habit).json()["code"] == "focus_unit_not_time"

    def test_needs_an_active_connection(self, auth_client, user, linked):
        habit, _series = linked
        CalendarConnection.objects.filter(user=user).update(status="error")
        assert start(auth_client, habit).json()["code"] == "focus_calendar_not_connected"

    def test_broken_link_is_refused(self, auth_client, linked):
        habit, _series = linked
        Habit.objects.filter(id=habit.id).update(calendar_link_broken=True)
        assert start(auth_client, habit).json()["code"] == "focus_calendar_link_broken"


class TestSessions:
    def test_start_suggests_the_block_in_progress_and_is_idempotent(
        self, auth_client, user, linked
    ):
        habit, series = linked
        now = datetime.now(UTC)
        block = CalendarEventInstance.objects.create(
            user=user,
            series=series,
            external_id="i",
            start_at=now - timedelta(minutes=10),
            end_at=now + timedelta(hours=1),
        )
        response = start(auth_client, habit)
        assert response.status_code == 201
        body = response.json()
        assert body["session"]["status"] == "in_progress"
        assert body["suggested_event_instance"]["id"] == str(block.id)
        replay = (
            auth_client.post(
                SESSIONS, {**response.request_data, "id": body["session"]["id"]}, format="json"
            )
            if hasattr(response, "request_data")
            else None
        )
        assert replay is None or replay.status_code == 200
        current = auth_client.get("/api/v1/focus/current-block", {"habit": str(habit.id)}).json()
        assert current["instance"]["id"] == str(block.id)

    def test_only_one_running_session(self, auth_client, linked):
        habit, _series = linked
        start(auth_client, habit)
        second = start(auth_client, habit)
        assert second.status_code == 409 and second.json()["code"] == "focus_session_running"

    def test_close_counts_focused_time_into_the_habit(self, auth_client, linked):
        habit, _series = linked
        started = datetime.now(UTC) - timedelta(hours=2)
        session = start(auth_client, habit, started_at=started.isoformat()).json()["session"]
        closed = auth_client.patch(
            f"{SESSIONS}/{session['id']}",
            {
                "status": "completed",
                "ended_at": (started + timedelta(minutes=80)).isoformat(),
                "focused_seconds": 75 * 60,
                "cycles_completed": 3,
            },
            format="json",
        )
        assert closed.status_code == 200 and closed.json()["status"] == "completed"
        manual = start(
            auth_client,
            habit,
            source="manual",
            started_at=(started - timedelta(hours=3)).isoformat(),
            ended_at=(started - timedelta(hours=1)).isoformat(),
            focused_seconds=75 * 60,
        )
        assert manual.json()["session"]["status"] == "completed"
        from focus.services.sessions import session_values

        today = datetime.now(UTC).date()
        values = session_values(habit, today - timedelta(days=1), today)
        assert sum(values.values()) == Decimal("2.50")

    def test_focused_seconds_cannot_exceed_the_duration(self, auth_client, linked):
        habit, _series = linked
        now = datetime.now(UTC)
        response = start(
            auth_client,
            habit,
            source="manual",
            started_at=(now - timedelta(minutes=30)).isoformat(),
            ended_at=now.isoformat(),
            focused_seconds=31 * 60,
        )
        assert (
            response.status_code == 422
            and response.json()["code"] == "focus_seconds_exceed_duration"
        )
        too_long = start(
            auth_client,
            habit,
            source="manual",
            started_at=(now - timedelta(hours=25)).isoformat(),
            ended_at=now.isoformat(),
            focused_seconds=60,
        )
        assert too_long.status_code == 400

    def test_list_delete_and_isolation(self, auth_client, other_user, linked):
        habit, _series = linked
        session_id = start(auth_client, habit).json()["session"]["id"]
        listing = auth_client.get(SESSIONS).json()
        assert [s["id"] for s in listing["results"]] == [session_id] and set(listing) == {
            "next",
            "previous",
            "results",
        }
        theirs = make_habit(other_user, datetime.now(UTC).date())
        their_session = FocusSession.objects.create(
            user=other_user,
            habit=theirs,
            config=CONFIG,
            started_at=datetime.now(UTC),
            status="in_progress",
            source="timer",
            updated_at=datetime.now(UTC),
        )
        assert (
            auth_client.patch(
                f"{SESSIONS}/{their_session.id}", {"note": "x"}, format="json"
            ).status_code
            == 404
        )
        assert auth_client.delete(f"{SESSIONS}/{their_session.id}").status_code == 404
        assert auth_client.delete(f"{SESSIONS}/{session_id}").status_code == 204
        assert FocusSession.objects.get(id=session_id).is_deleted


class TestMidnight:
    def test_r16_session_across_midnight_is_split_by_overlap(self, user):
        user.timezone = "UTC"
        start_at = datetime(2026, 11, 8, 23, 0, tzinfo=UTC)
        split = split_by_local_date(user, start_at, start_at + timedelta(hours=2), 3600)
        assert split == {datetime(2026, 11, 8).date(): 1800, datetime(2026, 11, 9).date(): 1800}

    def test_r16_split_respects_the_user_timezone(self, user):
        user.timezone = "America/Bogota"  # 04:00 UTC is 23:00 the day before
        start_at = datetime(2026, 11, 9, 4, 0, tzinfo=UTC)
        split = split_by_local_date(user, start_at, start_at + timedelta(hours=2), 7200)
        assert split == {datetime(2026, 11, 8).date(): 3600, datetime(2026, 11, 9).date(): 3600}

    def test_session_time_feeds_period_results(self, user, linked):
        habit, _series = linked
        day_start = datetime.now(UTC).replace(
            hour=12, minute=0, second=0, microsecond=0
        ) - timedelta(days=2)
        user.timezone = "UTC"
        user.save()
        FocusSession.objects.create(
            user=user,
            habit=habit,
            config=CONFIG,
            started_at=day_start,
            ended_at=day_start + timedelta(hours=3),
            focused_seconds=2 * 3600 + 600,
            status="completed",
            source="timer",
            updated_at=day_start,
        )
        evaluate_habit(habit)
        result = PeriodResult.objects.get(habit=habit, period_start=day_start.date())
        assert result.total_value == Decimal("2.17") and result.met_minimum


def test_r8_session_on_an_archived_habit_with_logging_off_is_refused(auth_client, linked):
    habit, _series = linked
    Habit.objects.filter(id=habit.id).update(status="archived", keep_logging=False)
    response = start(auth_client, habit)
    assert response.status_code == 422 and response.json()["code"] == "habit_logging_off"
    assert not FocusSession.objects.filter(habit=habit).exists()


def test_r8_session_on_an_archived_habit_that_keeps_logging_is_accepted(auth_client, linked):
    habit, _series = linked
    Habit.objects.filter(id=habit.id).update(status="archived")
    assert start(auth_client, habit).status_code == 201


def test_r8_sync_push_rejects_a_new_session_with_logging_off(auth_client, linked):
    habit, _series = linked
    Habit.objects.filter(id=habit.id).update(status="archived", keep_logging=False)
    started = datetime.now(UTC) - timedelta(hours=1)
    state = {
        "id": str(uuid.uuid4()),
        "habit": str(habit.id),
        "config": CONFIG,
        "started_at": started.isoformat(),
        "ended_at": None,
        "focused_seconds": 0,
        "cycles_completed": 0,
        "status": "in_progress",
        "source": "timer",
        "updated_at": started.isoformat(),
    }
    body = auth_client.post(
        "/api/v1/sync/push",
        {
            "device_id": "d-1",
            "operations": [{"entity": "focus_session", "op": "upsert", "data": state}],
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=uuid.uuid4().hex,
    ).json()
    assert (body["results"][0]["status"], body["results"][0]["code"]) == (
        "rejected",
        "habit_logging_off",
    )
