"""Offline sync (R13)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from core.models import SyncTombstone
from core.time import local_today
from habits.models import Reminder
from tracking.models import HabitLog
from tracking.services.sync import decode_cursor, encode_cursor, purge_tombstones
from tracking.tests.helpers import make_habit

pytestmark = pytest.mark.django_db
PUSH, PULL = "/api/v1/sync/push", "/api/v1/sync/pull"


@pytest.fixture
def water(user):
    return make_habit(user, local_today(user) - timedelta(days=3), minimum=Decimal("1.5"))


def log_op(habit, day, value, log_id=None, updated=None, op="upsert"):
    stamp = (updated or datetime.now(UTC)).isoformat()
    data = {
        "id": str(log_id or uuid.uuid4()),
        "habit": str(habit.id),
        "local_date": str(day),
        "value": value,
        "source": "quick",
        "client_created_at": stamp,
        "updated_at": stamp,
    }
    if op == "delete":
        data = {"id": data["id"], "updated_at": stamp}
    return {"entity": "habit_log", "op": op, "data": data}


def push(client, operations, key=None):
    return client.post(
        PUSH,
        {"device_id": "d-1", "operations": operations},
        format="json",
        HTTP_IDEMPOTENCY_KEY=key or uuid.uuid4().hex,
    )


def test_apply_duplicate_conflict_and_lww(auth_client, user, water):
    today = local_today(user)
    log_id = uuid.uuid4()
    t0 = datetime.now(UTC) - timedelta(minutes=10)
    first = push(
        auth_client, [log_op(water, today, 1, log_id, t0), log_op(water, today, 1, log_id, t0)]
    )
    statuses = [r["status"] for r in first.json()["results"]]
    assert first.status_code == 200 and statuses == ["applied", "duplicate"]
    newer = push(auth_client, [log_op(water, today, 2, log_id, t0 + timedelta(minutes=5))]).json()
    assert newer["results"][0]["status"] == "applied"
    assert newer["results"][0]["server_version"]["value"] == 2.0
    older = push(auth_client, [log_op(water, today, 9, log_id, t0 + timedelta(minutes=1))]).json()
    assert older["results"][0]["status"] == "conflict"
    assert older["results"][0]["server_version"]["value"] == 2.0
    stale_delete = push(
        auth_client, [log_op(water, today, 0, log_id, t0 + timedelta(minutes=2), op="delete")]
    ).json()
    assert stale_delete["results"][0]["status"] == "conflict"
    delete = push(
        auth_client, [log_op(water, today, 0, log_id, t0 + timedelta(minutes=6), op="delete")]
    ).json()
    assert (
        delete["results"][0]["status"] == "applied" and HabitLog.objects.get(id=log_id).is_deleted
    )


def test_clock_skew_and_rejections(auth_client, user, other_user, water):
    today = local_today(user)
    future = datetime.now(UTC) + timedelta(days=3)
    theirs = make_habit(other_user, today)
    body = push(
        auth_client,
        [
            log_op(water, today, 1, updated=future),
            log_op(water, today, -1),
            log_op(theirs, today, 1),
            {"entity": "habit_log", "op": "upsert", "data": {"id": str(uuid.uuid4())}},
        ],
    ).json()
    skewed, negative, foreign, broken = body["results"]
    assert skewed["status"] == "applied" and skewed["clock_skew"] is True
    assert negative["status"] == "rejected" and negative["code"] == "validation_error"
    assert "value" in negative["errors"]
    assert foreign["status"] == "rejected" and foreign["code"] == "not_found"
    assert broken["status"] == "rejected"


def test_another_users_log_id_is_not_found(auth_client, user, other_user, water):
    today = local_today(user)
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
    result = push(auth_client, [log_op(water, today, 1, their_log.id)]).json()["results"][0]
    assert result["status"] == "rejected" and result["code"] == "not_found"
    their_log.refresh_from_db()
    assert their_log.habit_id == theirs.id


def test_push_limits_and_idempotency(auth_client, user, water):
    today = local_today(user)
    assert push(auth_client, []).status_code == 400
    ops = [log_op(water, today, 1)]
    first = push(auth_client, ops, key="sync-key-0001")
    replay = push(auth_client, ops, key="sync-key-0001")
    assert first.json() == replay.json()
    assert (
        auth_client.post(PUSH, {"device_id": "d", "operations": ops}, format="json").status_code
        == 422
    )


def test_session_push(auth_client, user):
    from focus.models import FocusSession
    from integrations.models import CalendarConnection, CalendarEventSeries, CalendarSource

    connection = CalendarConnection.objects.create(user=user, access_token="x")
    source = CalendarSource.objects.create(
        user=user, connection=connection, external_id="c", name="W", included=True
    )
    series = CalendarEventSeries.objects.create(
        user=user, source=source, external_id="s", title="F"
    )
    habit = make_habit(
        user, local_today(user) - timedelta(days=2), unit="hours", minimum=Decimal("1")
    )
    from habits.models import Habit

    Habit.objects.filter(id=habit.id).update(link_type="calendar", calendar_series_id=series.id)
    started = datetime.now(UTC) - timedelta(hours=2)
    session_id = str(uuid.uuid4())
    state = {
        "id": session_id,
        "habit": str(habit.id),
        "config": {"work_minutes": 25, "break_minutes": 5, "long_break_minutes": None, "cycles": 4},
        "started_at": started.isoformat(),
        "ended_at": None,
        "focused_seconds": 0,
        "cycles_completed": 0,
        "status": "in_progress",
        "source": "timer",
        "updated_at": started.isoformat(),
    }
    body = push(auth_client, [{"entity": "focus_session", "op": "upsert", "data": state}]).json()
    assert body["results"][0]["status"] == "applied", body
    closed = {
        **state,
        "status": "completed",
        "ended_at": (started + timedelta(minutes=60)).isoformat(),
        "focused_seconds": 3000,
        "updated_at": (started + timedelta(minutes=60)).isoformat(),
    }
    body = push(auth_client, [{"entity": "focus_session", "op": "upsert", "data": closed}]).json()
    assert body["results"][0]["server_version"]["status"] == "completed"
    assert FocusSession.objects.get(id=session_id).focused_seconds == 3000
    bad = {**closed, "focused_seconds": 99999, "updated_at": datetime.now(UTC).isoformat()}
    body = push(auth_client, [{"entity": "focus_session", "op": "upsert", "data": bad}]).json()
    assert body["results"][0]["code"] == "focus_seconds_exceed_duration"


def test_pull_snapshot_cursor_and_tombstones(auth_client, user, other_user, water):
    today = local_today(user)
    push(auth_client, [log_op(water, today, 1)])
    make_habit(other_user, today)
    snapshot = auth_client.get(PULL).json()
    entities = {c["entity"] for c in snapshot["changes"]}
    assert {"habit", "habit_log", "focus_preset"} <= entities
    assert all(c["op"] == "upsert" for c in snapshot["changes"])
    assert {c["data"]["id"] for c in snapshot["changes"] if c["entity"] == "habit"} == {
        str(water.id)
    }
    seqs = [c["change_seq"] for c in snapshot["changes"]]
    assert seqs == sorted(seqs) and snapshot["has_more"] is False

    reminder = Reminder.objects.create(user=user, habit=water, local_time="09:00")
    log_row = HabitLog.objects.get(habit=water)
    log_row.is_deleted = True
    log_row.save()
    reminder.delete()
    changes = auth_client.get(PULL, {"cursor": snapshot["next_cursor"]}).json()["changes"]
    ops = [(c["entity"], c["op"]) for c in changes]
    assert ("habit_log", "delete") in ops and ("reminder", "delete") in ops
    assert all(c["data"] is None for c in changes if c["op"] == "delete")


def test_pull_pages(auth_client, user, water):
    first = auth_client.get(PULL, {"limit": 1}).json()
    assert len(first["changes"]) == 1 and first["has_more"] is True
    rest = auth_client.get(PULL, {"cursor": first["next_cursor"], "limit": 1000}).json()
    assert first["changes"][0]["id"] not in {c["id"] for c in rest["changes"]}


def test_cursor_validation_and_expiry(auth_client):
    assert auth_client.get(PULL, {"cursor": "not-a-cursor"}).json()["code"] == "invalid_cursor"
    old = encode_cursor(5, datetime.now(UTC) - timedelta(days=91))
    response = auth_client.get(PULL, {"cursor": old})
    assert response.status_code == 410 and response.json()["code"] == "sync_cursor_expired"
    assert decode_cursor(encode_cursor(7)) == 7


def test_purge_tombstones(user, water):
    old = datetime.now(UTC) - timedelta(days=100)
    SyncTombstone.objects.create(user=user, entity="reminder", object_id=uuid.uuid4(), change_seq=1)
    SyncTombstone.objects.update(deleted_at=old)
    HabitLog.objects.create(
        id=uuid.uuid4(),
        user=user,
        habit=water,
        local_date=local_today(user),
        value=1,
        source="manual",
        client_created_at=old,
        updated_at=old,
        is_deleted=True,
    )
    assert purge_tombstones() == 2


def test_purge_task_is_scheduled_daily():
    from django.conf import settings

    from tracking.tasks import purge_tombstones as task

    entry = settings.CELERY_BEAT_SCHEDULE["purge-tombstones"]
    assert entry["task"] == "tracking.tasks.purge_tombstones" and task() == 0
