"""Today, Week and Calendar views (R3, R4, R5, R8, R10, R12)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest import mock

import pytest

from core.periods import week_start
from core.time import local_today
from habits.models import Habit
from tracking.models import PeriodResult
from tracking.selectors.views import day_status, load, month_view, today_view, week_view
from tracking.services.evaluation import evaluate_habit
from tracking.tests.helpers import log, make_habit

pytestmark = pytest.mark.django_db


@pytest.fixture
def today(user):
    return local_today(user)


@pytest.fixture
def water(user, today):
    return make_habit(user, today - timedelta(days=6), minimum=Decimal("1.5"), target=Decimal("2"))


def test_today_lists_progress_summary_and_counts(auth_client, user, water, today):
    log(water, today, 1)
    quit_ = make_habit(user, today - timedelta(days=3), kind="negative")
    log(quit_, today - timedelta(days=1), negative_status="relapse")
    evaluate_habit(water)
    evaluate_habit(quit_)
    body = auth_client.get("/api/v1/today").json()
    assert body["date"] == str(today)
    assert body["week"]["start"] == str(week_start(today, user.week_start_day))
    lines = {line["habit"]["id"]: line for line in body["habits"]}
    water_line = lines[str(water.id)]
    assert water_line["today"]["total_value"] == 1.0 and water_line["today"]["logs_count"] == 1
    assert water_line["period"]["minimum"] == 1.5 and not water_line["period"]["met_minimum"]
    assert lines[str(quit_.id)]["period"]["at_risk"] is True
    assert body["summary"]["due"] == 2 and body["summary"]["met"] == 0
    assert body["wallet"] == {"balance": 10, "available_freezes": 0}  # two clean days
    assert body["unread_notifications"] == 0 and body["calendar_blocks"] == []


def test_r8_today_never_lists_archived_habits(auth_client, user, water, today):
    archived = make_habit(user, today - timedelta(days=2))
    Habit.objects.filter(id=archived.id).update(status="archived")
    body = auth_client.get("/api/v1/today").json()
    assert [line["habit"]["id"] for line in body["habits"]] == [str(water.id)]
    assert [line["priority"] for line in body["habits"]] == [1]


def test_today_date_bounds(auth_client, today):
    tomorrow = auth_client.get("/api/v1/today", {"date": str(today + timedelta(days=1))})
    later = auth_client.get("/api/v1/today", {"date": str(today + timedelta(days=2))})
    assert (tomorrow.status_code, later.status_code) == (200, 400)


def test_at_risk_after_most_of_the_period(user, water, today):
    from core.time import local_midnight

    late = local_midnight(user, today) + timedelta(hours=20)
    early = local_midnight(user, today) + timedelta(hours=8)
    assert today_view(user, today, late)["summary"]["at_risk"] == 1
    assert today_view(user, today, early)["summary"]["at_risk"] == 0


def test_day_statuses(user, water, today):
    log(water, today - timedelta(days=1), 2)
    log(water, today - timedelta(days=2), 0.5)
    evaluate_habit(water)
    data = load([water], today - timedelta(days=7), today + timedelta(days=1))[water.id]
    status = {n: day_status(data, today - timedelta(days=n), today) for n in range(-1, 8)}
    assert status[1] == "met" and status[2] == "partial" and status[3] == "missed"
    assert status[0] == "pending" and status[-1] == "pending" and status[7] == "not_due"
    PeriodResult.objects.filter(habit=water, period_start=today - timedelta(days=3)).update(
        protected_by_freeze=True
    )
    data = load([water], today - timedelta(days=7), today)[water.id]
    assert day_status(data, today - timedelta(days=3), today) == "protected"


def test_week_view(auth_client, user, water, today):
    start = week_start(today, user.week_start_day)
    weekly = make_habit(user, start - timedelta(days=7), frequency="weekly", minimum=Decimal("3"))
    log(weekly, start, 2)
    body = auth_client.get("/api/v1/week").json()
    assert body["days"][0] == str(start) and len(body["days"]) == 7
    rows = {row["habit"]["id"]: row for row in body["habits"]}
    assert {c["status"] for c in rows[str(weekly.id)]["cells"]} <= {"logged", "empty"}
    assert rows[str(weekly.id)]["counters"]["total_value"] == 2.0
    assert body["report_available"] is False
    bad = auth_client.get("/api/v1/week", {"start": str(start + timedelta(days=1))})
    assert bad.status_code == 400


def test_week_counters_daily(user, today):
    start = week_start(today, user.week_start_day) - timedelta(days=7)
    # The shared `water` habit starts six days ago, so on the last day of a
    # week it does not exist yet in the previous week; start this one earlier.
    habit = make_habit(user, start - timedelta(days=7), minimum=Decimal("1.5"), target=Decimal("2"))
    for n in range(7):
        log(habit, start + timedelta(days=n), 2)
    row = next(r for r in week_view(user, start)["habits"] if r["habit"]["id"] == habit.id)
    counters = row["counters"]
    assert counters["met_days"] == counters["due_days"] and counters["met_minimum"]


def test_month_view(auth_client, user, water, today):
    log(water, today - timedelta(days=1), 2)
    evaluate_habit(water)
    body = auth_client.get("/api/v1/calendar/month", {"year": today.year, "month": today.month})
    assert body.status_code == 200
    days = {d["date"]: d for d in body.json()["days"]}
    if str(today - timedelta(days=1)) in days:
        yesterday = days[str(today - timedelta(days=1))]
        assert yesterday["met"] == 1 and yesterday["completion_rate"] == 1.0
    assert auth_client.get("/api/v1/calendar/month", {"year": 2019, "month": 1}).status_code == 400


def test_month_rates_only_closed_days(user, water, today):
    month = month_view(user, today.year, today.month)
    current = next(d for d in month["days"] if d["date"] == today)
    assert current["completion_rate"] is None and current["due"] == 1


def test_calendar_day_and_isolation(auth_client, user, other_user, water, today):
    log(water, today, 1)
    theirs = make_habit(other_user, today)
    log(theirs, today, 1)
    body = auth_client.get(f"/api/v1/calendar/days/{today}").json()
    assert [h["habit"]["id"] for h in body["habits"]] == [str(water.id)]
    assert len(body["habits"][0]["logs"]) == 1 and body["events"] == []
    assert auth_client.get("/api/v1/calendar/days/2026-13-01").status_code == 404


def test_views_require_a_session(api_client):
    assert api_client.get("/api/v1/today").status_code == 401


def test_linked_block_in_progress_has_priority(user, today):
    from integrations.models import (
        CalendarConnection,
        CalendarEventInstance,
        CalendarEventSeries,
        CalendarSource,
    )

    connection = CalendarConnection.objects.create(user=user, access_token="x")
    source = CalendarSource.objects.create(
        user=user, connection=connection, external_id="c", name="W", included=True
    )
    series = CalendarEventSeries.objects.create(
        user=user, source=source, external_id="s", title="Deep"
    )
    linked = make_habit(user, today - timedelta(days=1), unit="hours", minimum=Decimal("1"))
    Habit.objects.filter(id=linked.id).update(link_type="calendar", calendar_series_id=series.id)
    make_habit(user, today - timedelta(days=1))
    now = datetime.now(UTC)
    CalendarEventInstance.objects.create(
        user=user,
        series=series,
        external_id=str(uuid.uuid4()),
        start_at=now - timedelta(minutes=5),
        end_at=now + timedelta(minutes=55),
    )
    with mock.patch("tracking.selectors.views.local_today", return_value=today):
        body = today_view(user, today, now)
    assert body["habits"][0]["habit"]["id"] == linked.id and body["habits"][0]["priority"] == 0
    assert body["calendar_blocks"][0]["in_progress"] is True


def test_r12_today_week_days_match_the_calendar_month(auth_client, user, water, today):
    from core.periods import week_start

    log(water, today - timedelta(days=1), 2)
    evaluate_habit(water)
    body = auth_client.get("/api/v1/today").json()
    first = week_start(today, user.week_start_day)
    assert [d["date"] for d in body["week_days"]] == [
        str(first + timedelta(days=n)) for n in range(7)
    ]
    month = {}
    for day in {first, first + timedelta(days=6)}:
        listing = auth_client.get("/api/v1/calendar/month", {"year": day.year, "month": day.month})
        month.update({d["date"]: d for d in listing.json()["days"]})
    for item in body["week_days"]:
        assert set(item) == {"date", "due", "met", "completion_rate"}
        expected = month[item["date"]]
        assert (item["due"], item["met"], item["completion_rate"]) == (
            expected["due"],
            expected["met"],
            expected["completion_rate"],
        )
    future = [d for d in body["week_days"] if d["date"] > str(today)]
    assert all(d["met"] == 0 for d in future)
