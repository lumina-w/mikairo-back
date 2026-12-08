"""ADR 0013: a pull never skips a change committed late by a slow writer."""

import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from django.db import connection, transaction

from accounts.tests.factories import UserFactory
from core.models import committed_change_seq
from core.time import local_today
from tracking.models import HabitLog
from tracking.services.sync import decode_cursor, pull
from tracking.tests.helpers import make_habit

pytestmark = pytest.mark.django_db(transaction=True)


def new_log(habit, day):
    now = datetime.now(UTC)
    return HabitLog.objects.create(
        id=uuid.uuid4(),
        user=habit.user,
        habit=habit,
        local_date=day,
        value=1,
        source="manual",
        client_created_at=now,
        updated_at=now,
    )


def run(target, results, key):
    def wrapper():
        try:
            results[key] = target()
        finally:
            connection.close()

    thread = threading.Thread(target=wrapper, daemon=True)
    thread.start()
    return thread


def test_a_slow_writer_is_never_skipped():
    user = UserFactory()
    habit = make_habit(user, local_today(user) - timedelta(days=2))
    day = local_today(user)
    holding = threading.Event()
    release = threading.Event()
    results: dict = {}

    def slow_writer():
        with transaction.atomic():
            log = new_log(habit, day)
            holding.set()
            assert release.wait(10)
        return log.id

    slow = run(slow_writer, results, "slow")
    assert holding.wait(10)

    fast = run(lambda: new_log(habit, day).id, results, "fast")
    reader = run(lambda: pull(user, None, 500), results, "pull")
    fast.join(0.5)
    reader.join(0.1)
    # Both wait for the slow writer: nothing can commit or be read past it.
    assert fast.is_alive() and reader.is_alive()

    release.set()
    for thread in (slow, fast, reader):
        thread.join(10)
        assert not thread.is_alive()

    first = results["pull"]
    seen = {c["id"] for c in first["changes"] if c["entity"] == "habit_log"}
    assert results["slow"] in seen
    rest = pull(user, first["next_cursor"], 500)
    seen |= {c["id"] for c in rest["changes"] if c["entity"] == "habit_log"}
    assert {results["slow"], results["fast"]} <= seen


def test_change_seq_follows_commit_order():
    user = UserFactory()
    habit = make_habit(user, local_today(user) - timedelta(days=2))
    day = local_today(user)
    holding = threading.Event()
    release = threading.Event()
    results: dict = {}

    def slow_writer():
        with transaction.atomic():
            log = new_log(habit, day)
            holding.set()
            assert release.wait(10)
        return log.id

    slow = run(slow_writer, results, "slow")
    assert holding.wait(10)
    fast = run(lambda: new_log(habit, day).id, results, "fast")
    fast.join(0.5)
    assert fast.is_alive()
    release.set()
    slow.join(10)
    fast.join(10)
    seq = {row.id: row.change_seq for row in HabitLog.objects.filter(habit=habit)}
    assert seq[results["slow"]] < seq[results["fast"]]


def test_watermark_and_cursor_never_pass_committed_values():
    user = UserFactory()
    habit = make_habit(user, local_today(user) - timedelta(days=2))
    new_log(habit, local_today(user))
    watermark = committed_change_seq()
    page = pull(user, None, 500)
    assert decode_cursor(page["next_cursor"]) == watermark
    assert all(c["change_seq"] <= watermark for c in page["changes"])
