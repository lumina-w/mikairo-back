"""Dashboard (R5, R10, R16, R17, R18)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from categories.models import Category
from core.time import local_today
from habits.models import Habit
from reports.selectors.dashboard import Scope, heatmap, level, trend
from tracking.services.evaluation import evaluate_habit
from tracking.tests.helpers import log, make_habit

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(user):
    today = local_today(user)
    health = Category.objects.create(user=user, name="Health", color="green")
    water = make_habit(user, today - timedelta(days=10), minimum=Decimal("1.5"))
    Habit.objects.filter(id=water.id).update(category=health)
    quit_ = make_habit(user, today - timedelta(days=10), kind="negative")
    for n in range(1, 11):
        log(water, today - timedelta(days=n), 2 if n % 2 else 1)
    log(quit_, today - timedelta(days=2), negative_status="relapse")
    evaluate_habit(water)
    evaluate_habit(quit_)
    water.refresh_from_db()
    return water, quit_, health, today


def test_summary(mid_month, auth_client, user, setup):
    body = auth_client.get("/api/v1/dashboard/summary", {"period": "month"}).json()
    assert body["period"] == "month" and body["range_start"].endswith("-01")
    assert body["periods_due"] > 0 and 0 <= body["compliance_rate"] <= 1
    assert body["habits_active"] == 2 and body["habits_at_risk"] >= 1
    user.refresh_from_db()
    assert body["coins_balance"] == user.coin_balance > 0 and body["focus_minutes"] == 0
    if body["longest_current_streak"]:
        assert body["longest_current_streak"]["streak"] >= 1


def test_habits_and_filters(auth_client, user, setup):
    water, quit_, health, _today = setup
    rows = auth_client.get("/api/v1/dashboard/habits").json()["habits"]
    assert {r["habit"]["id"] for r in rows} == {str(water.id), str(quit_.id)}
    negative = auth_client.get("/api/v1/dashboard/habits", {"kind": "negative"}).json()["habits"]
    assert [r["habit"]["id"] for r in negative] == [str(quit_.id)] and negative[0]["at_risk"]
    by_cat = auth_client.get("/api/v1/dashboard/habits", {"category": str(health.id)}).json()
    assert [r["habit"]["id"] for r in by_cat["habits"]] == [str(water.id)]
    none = auth_client.get("/api/v1/dashboard/habits", {"category": "none"}).json()["habits"]
    assert [r["habit"]["id"] for r in none] == [str(quit_.id)]
    assert auth_client.get("/api/v1/dashboard/habits", {"category": "x"}).status_code == 400
    assert auth_client.get("/api/v1/dashboard/habits", {"period": "year"}).status_code == 400


def test_categories_group_uncategorized(auth_client, setup):
    body = auth_client.get("/api/v1/dashboard/categories", {"period": "quarter"}).json()
    names = [c["name"] for c in body["categories"]]
    assert names == ["Health", None]
    assert body["categories"][0]["color"] == "green"


def test_trend_weeks(user, setup):
    _water, _quit, _health, today = setup
    weeks = trend(Scope(user, period="month", anchor=today))["weeks"]
    assert weeks and all(w["periods_due"] >= w["periods_met"] for w in weeks)


def test_heatmap(auth_client, user, setup):
    _water, _quit, _health, today = setup
    body = auth_client.get("/api/v1/dashboard/heatmap", {"year": today.year}).json()
    assert len(body["days"]) in (365, 366)
    yesterday = next(d for d in body["days"] if d["date"] == str(today - timedelta(days=1)))
    assert yesterday["due"] == 2 and yesterday["level"] == level(yesterday["completion_rate"])
    assert auth_client.get("/api/v1/dashboard/heatmap").status_code == 400
    assert [level(v) for v in (None, 0, 0.1, 0.3, 0.9, 1.0)] == [0, 0, 1, 2, 3, 4]
    assert heatmap(Scope(user), 2021)["days"][0]["due"] == 0


def test_planned_vs_logged_and_focus(auth_client, user):
    from focus.models import FocusSession
    from integrations.models import (
        CalendarConnection,
        CalendarEventInstance,
        CalendarEventSeries,
        CalendarSource,
    )

    today = local_today(user)
    connection = CalendarConnection.objects.create(user=user, access_token="x")
    source = CalendarSource.objects.create(
        user=user, connection=connection, external_id="c", name="W", included=True
    )
    series = CalendarEventSeries.objects.create(
        user=user, source=source, external_id="s", title="Deep"
    )
    habit = make_habit(user, today - timedelta(days=3), unit="hours", minimum=Decimal("1"))
    Habit.objects.filter(id=habit.id).update(link_type="calendar", calendar_series_id=series.id)
    now = datetime.now(UTC)
    CalendarEventInstance.objects.create(
        user=user,
        series=series,
        external_id=str(uuid.uuid4()),
        start_at=now - timedelta(hours=3),
        end_at=now - timedelta(hours=1),
    )
    FocusSession.objects.create(
        user=user,
        habit=habit,
        config={},
        started_at=now - timedelta(hours=3),
        ended_at=now - timedelta(hours=2),
        focused_seconds=3000,
        status="completed",
        source="timer",
        updated_at=now,
    )
    planned = auth_client.get("/api/v1/dashboard/planned-vs-logged").json()
    assert planned["total"] == {"planned_minutes": 120, "timer_minutes": 50, "manual_minutes": 0}
    focus = auth_client.get("/api/v1/dashboard/focus").json()
    assert focus["by_habit"][0]["minutes"] == 50 and focus["by_habit"][0]["sessions"] == 1
    assert focus["by_category"] == [{"category": None, "name": None, "color": None, "minutes": 50}]


def test_scope_is_the_requesting_user(auth_client, other_user, setup):
    make_habit(other_user, local_today(other_user) - timedelta(days=3))
    rows = auth_client.get("/api/v1/dashboard/habits").json()["habits"]
    assert len(rows) == 2
