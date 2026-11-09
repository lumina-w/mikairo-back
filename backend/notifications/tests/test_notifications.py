from datetime import timedelta

import pytest

from core.time import local_today
from notifications.models import Notification
from tracking.models import Milestone
from tracking.services.evaluation import evaluate_habit
from tracking.tests.helpers import log, make_habit

pytestmark = pytest.mark.django_db


@pytest.fixture
def streak(user, django_capture_on_commit_callbacks):
    today = local_today(user)
    habit = make_habit(user, today - timedelta(days=8))
    for n in range(1, 8):
        log(habit, today - timedelta(days=n), 2)
    with django_capture_on_commit_callbacks(execute=True):
        evaluate_habit(habit)
    return habit


def test_milestone_creates_one_notification(user, streak):
    evaluate_habit(streak)
    notes = Notification.objects.filter(user=user, type="milestone")
    assert notes.count() == 1 and notes.get().payload["threshold_days"] == 7


def test_list_read_and_read_all(auth_client, user, other_user, streak):
    Notification.objects.create(
        user=user, type="weekly_report", payload={"week_start": "2026-11-02"}
    )
    Notification.objects.create(user=other_user, type="weekly_report", payload={})
    page = auth_client.get("/api/v1/notifications", {"unread": "true"}).json()
    assert set(page) == {"next", "previous", "results"} and len(page["results"]) == 2
    first = page["results"][0]["id"]
    read = auth_client.post(f"/api/v1/notifications/{first}/read").json()
    assert read["read_at"] is not None
    assert len(auth_client.get("/api/v1/notifications", {"unread": "false"}).json()["results"]) == 1
    assert auth_client.post("/api/v1/notifications/read-all").json() == {"updated": 1}
    theirs = Notification.objects.get(user=other_user)
    assert auth_client.post(f"/api/v1/notifications/{theirs.id}/read").status_code == 404


def test_milestones_list_and_seen(auth_client, user, streak):
    body = auth_client.get("/api/v1/milestones", {"unseen": "true"}).json()
    assert body["count"] == 1
    milestone = body["results"][0]
    assert milestone["threshold_days"] == 7 and "7" in milestone["message"]
    seen = auth_client.post(f"/api/v1/milestones/{milestone['id']}/seen").json()
    assert seen["seen_at"] is not None
    assert auth_client.get("/api/v1/milestones", {"unseen": "true"}).json()["count"] == 0
    Milestone.objects.filter(id=milestone["id"]).update(revoked_at=seen["seen_at"])
    assert auth_client.get("/api/v1/milestones").json()["count"] == 0


def test_milestone_message_follows_the_locale(auth_client, user, streak):
    user.locale = "es"
    user.save()
    message = auth_client.get("/api/v1/milestones").json()["results"][0]["message"]
    assert message == "7 días seguidos. ¡Sigue así!"


def test_calendar_signals_notify(user):
    from integrations.models import CalendarConnection
    from integrations.signals import calendar_sync_error

    connection = CalendarConnection.objects.create(user=user, access_token="x")
    calendar_sync_error.send(CalendarConnection, connection=connection, code="token_revoked")
    assert Notification.objects.get(user=user).payload == {"error_code": "token_revoked"}
