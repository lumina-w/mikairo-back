from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from core.periods import week_start
from notifications.models import Notification
from reports.models import WeeklyReport
from reports.services.weekly import generate
from tracking.services.evaluation import evaluate_habit, evaluate_user
from tracking.tests.helpers import log, make_habit

pytestmark = pytest.mark.django_db
# Monday 9 November 2026 10:00 in Bogota; the previous week is 2 to 8 November.
NOW = datetime(2026, 11, 9, 15, 0, tzinfo=UTC)
WEEK = datetime(2026, 11, 2).date()


@pytest.fixture
def habits(user):
    user.timezone = "America/Bogota"
    user.week_start_day = 0
    user.save()
    water = make_habit(user, WEEK - timedelta(days=3), minimum=Decimal("1.5"), target=Decimal("2"))
    quit_ = make_habit(user, WEEK, kind="negative")
    for n in range(7):
        log(water, WEEK + timedelta(days=n), 2 if n < 5 else 1)
    log(quit_, WEEK + timedelta(days=2), negative_status="relapse")
    evaluate_habit(water, NOW)
    evaluate_habit(quit_, NOW)
    return water, quit_


def test_the_hourly_job_writes_the_report_once(user, habits, django_capture_on_commit_callbacks):
    assert week_start(WEEK, 0) == WEEK
    with django_capture_on_commit_callbacks(execute=True):
        evaluate_user(user, NOW)
    with django_capture_on_commit_callbacks(execute=True) as second:
        evaluate_user(user, NOW)
    assert second == []
    report = WeeklyReport.objects.get(user=user)
    assert (report.week_start, report.week_end, report.week_number) == (
        WEEK,
        WEEK + timedelta(days=6),
        45,
    )
    summary = report.payload["summary"]
    assert summary["habits_due"] == 2 and summary["habits_met"] == 1
    assert summary["coins_earned"] == 10 * 5 + 5 * 6
    lines = {line["kind"]: line for line in report.payload["habits"]}
    assert lines["positive"]["daily_average"] == 1.71 and lines["positive"]["met_minimum"]
    assert not lines["positive"]["met_target"]
    assert lines["negative"]["clean_days"] == 6 and lines["negative"]["due_days"] == 7
    assert Notification.objects.filter(user=user, type="weekly_report").count() == 1


def test_no_report_mid_week(user, habits, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        evaluate_user(user, NOW + timedelta(days=2))
    assert not WeeklyReport.objects.filter(user=user, week_start=WEEK + timedelta(days=7)).exists()


def test_late_edit_regenerates(user, habits, django_capture_on_commit_callbacks):
    water, _quit = habits
    with django_capture_on_commit_callbacks(execute=True):
        evaluate_user(user, NOW)
    log(water, WEEK + timedelta(days=5), 1)
    with django_capture_on_commit_callbacks(execute=True) as queued:
        evaluate_habit(water, NOW)
    assert queued, "the edit must queue the regeneration after commit"
    report = WeeklyReport.objects.get(user=user)
    line = next(line for line in report.payload["habits"] if line["kind"] == "positive")
    assert line["total_value"] == 13.0
    assert Notification.objects.filter(user=user, type="weekly_report").count() == 1


def test_api_list_detail_read_and_scope(auth_client, user, other_user, habits):
    generate(user, WEEK, NOW)
    generate(other_user, WEEK, NOW)
    listing = auth_client.get("/api/v1/reports/weekly").json()
    assert listing["count"] == 1 and listing["results"][0]["habits_due"] == 2
    detail = auth_client.get(f"/api/v1/reports/weekly/{WEEK}").json()
    assert detail["payload"]["summary"]["habits_due"] == 2 and detail["read_at"] is None
    assert auth_client.post(f"/api/v1/reports/weekly/{WEEK}/read").json()["read_at"]
    assert auth_client.get("/api/v1/reports/weekly/2026-10-26").status_code == 404
    assert auth_client.get("/api/v1/reports/weekly/2026-02-30").status_code == 404


def test_the_task_skips_an_inactive_user(user, habits):
    from reports.tasks import generate_weekly_report

    user.is_active = False
    user.save()
    assert generate_weekly_report(str(user.id), WEEK.isoformat()) is False
    assert not WeeklyReport.objects.filter(user=user).exists()


def test_reports_wait_for_the_commit(user, habits):
    # Without the commit the task is not queued: nothing is generated yet.
    evaluate_user(user, NOW)
    assert not WeeklyReport.objects.filter(user=user).exists()
