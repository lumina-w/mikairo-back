"""Google Calendar integration with a fake provider (no network)."""

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest

from core import crypto
from core.models import AuditAction, AuditLog
from habits.models import Habit
from integrations.models import (
    CalendarConnection,
    CalendarEventInstance,
    CalendarEventSeries,
    CalendarSource,
)
from integrations.providers.google import SCOPE, ProviderError, SyncResult, TokenSet
from integrations.services.sync import sync_connection
from integrations.signals import calendar_link_broken, calendar_sync_error
from tracking.tests.helpers import TODAY, make_habit

pytestmark = pytest.mark.django_db


class FakeProvider:
    events: list = []
    full_events: list | None = None
    expired = False
    scopes = [SCOPE]
    revoked: list = []
    fail: str | None = None

    def authorization_url(self, state, challenge):
        from integrations.providers.google import GoogleCalendarProvider

        return GoogleCalendarProvider().authorization_url(state, challenge)

    def exchange_code(self, code, verifier):
        assert verifier
        return TokenSet(
            "access-1", "refresh-1", datetime.now(UTC) + timedelta(hours=1), self.scopes
        )

    def refresh(self, token):
        if self.fail:
            raise ProviderError(self.fail)
        return TokenSet("access-2", "", datetime.now(UTC) + timedelta(hours=1), [SCOPE])

    def revoke(self, token):
        FakeProvider.revoked.append(token)

    def list_calendars(self, token):
        return [
            {"id": "ana@example.com", "name": "Ana", "color": "#111", "primary": True},
            {"id": "work@group", "name": "Work", "color": "#222", "primary": False},
        ]

    def sync_events(self, token, calendar_id, sync_token, start, end):
        if self.expired and sync_token:
            FakeProvider.expired = False
            return SyncResult(full_resync_required=True)
        events = (
            self.full_events if (not sync_token and self.full_events is not None) else self.events
        )
        return SyncResult(events=list(events), next_sync_token=f"tok-{calendar_id}")


def event(eid, series=None, start=None, hours=2, status="confirmed", title="Focus block"):
    start = start or datetime.now(UTC) + timedelta(hours=1)
    data = {
        "id": eid,
        "status": status,
        "summary": title,
        "start": {"dateTime": start.isoformat()},
        "end": {"dateTime": (start + timedelta(hours=hours)).isoformat()},
    }
    if series:
        data["recurringEventId"] = series
    return data


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    FakeProvider.events, FakeProvider.full_events, FakeProvider.expired = [], None, False
    FakeProvider.scopes, FakeProvider.revoked, FakeProvider.fail = [SCOPE], [], None
    monkeypatch.setattr("integrations.services.oauth.get_provider", lambda *a: FakeProvider())
    monkeypatch.setattr("integrations.services.sync.get_provider", lambda *a: FakeProvider())
    monkeypatch.setattr("django.db.transaction.on_commit", lambda func, **kw: func())
    return FakeProvider


def connect(client):
    url = client.post("/api/v1/integrations/google-calendar/connect").json()["authorization_url"]
    state = parse_qs(urlsplit(url).query)["state"][0]
    return client.get(
        "/api/v1/integrations/google-calendar/callback", {"code": "c", "state": state}
    )


class TestOAuth:
    def test_authorization_url_has_pkce_state_and_readonly_scope(self, auth_client):
        url = auth_client.post("/api/v1/integrations/google-calendar/connect").json()[
            "authorization_url"
        ]
        query = parse_qs(urlsplit(url).query)
        assert query["scope"] == [SCOPE]
        assert query["code_challenge_method"] == ["S256"] and query["code_challenge"][0]
        assert query["access_type"] == ["offline"] and query["state"][0]

    def test_callback_stores_encrypted_tokens_and_sources(self, auth_client, user, fake):
        fake.events = [event("e1")]
        response = connect(auth_client)
        assert response.status_code == 302 and response["Location"].endswith("result=connected")
        connection = CalendarConnection.objects.get(user=user)
        assert (
            connection.access_token != "access-1"
            and crypto.decrypt(connection.access_token) == "access-1"
        )
        assert connection.account_email == "ana@example.com"
        sources = {
            s.external_id: s.included for s in CalendarSource.objects.filter(connection=connection)
        }
        assert sources == {"ana@example.com": True, "work@group": False}
        assert CalendarEventInstance.objects.filter(user=user).count() == 1
        assert AuditLog.objects.filter(user=user, action=AuditAction.CALENDAR_CONNECT).exists()
        status = auth_client.get("/api/v1/integrations/calendar").json()
        assert status["connected"] and "access_token" not in str(status)

    def test_state_is_single_use(self, auth_client):
        url = auth_client.post("/api/v1/integrations/google-calendar/connect").json()[
            "authorization_url"
        ]
        state = parse_qs(urlsplit(url).query)["state"][0]
        auth_client.get(
            "/api/v1/integrations/google-calendar/callback", {"code": "c", "state": state}
        )
        CalendarConnection.objects.all().delete()
        again = auth_client.get(
            "/api/v1/integrations/google-calendar/callback", {"code": "c", "state": state}
        )
        assert "code=invalid_state" in again["Location"]

    def test_wrong_state_and_wider_scopes_are_refused(self, auth_client, fake):
        bad = auth_client.get(
            "/api/v1/integrations/google-calendar/callback", {"code": "c", "state": "x"}
        )
        assert "code=invalid_state" in bad["Location"]
        fake.scopes = [SCOPE, "https://www.googleapis.com/auth/calendar"]
        refused = connect(auth_client)
        assert "code=invalid_scope" in refused["Location"] and fake.revoked
        assert not CalendarConnection.objects.exists()

    def test_second_connection_is_refused(self, auth_client):
        connect(auth_client)
        assert auth_client.post("/api/v1/integrations/google-calendar/connect").status_code == 409

    def test_disconnect_revokes_and_breaks_links(self, auth_client, user, fake):
        fake.events = [event("i1", series="s1")]
        connect(auth_client)
        series = CalendarEventSeries.objects.get(user=user)
        habit = make_habit(user, TODAY, unit="hours")
        Habit.objects.filter(id=habit.id).update(link_type="calendar", calendar_series_id=series.id)
        assert auth_client.delete("/api/v1/integrations/google-calendar").status_code == 204
        assert fake.revoked and not CalendarConnection.objects.exists()
        habit.refresh_from_db()
        assert habit.calendar_link_broken and habit.link_type == "calendar"
        assert AuditLog.objects.filter(action=AuditAction.CALENDAR_DISCONNECT).exists()
        assert auth_client.delete("/api/v1/integrations/google-calendar").status_code == 404

    def test_account_deletion_revokes_and_breaks_links(self, auth_client, user, fake):
        from core import registry
        from integrations.services.oauth import end_connection_on_deletion

        assert end_connection_on_deletion in registry.deletion_hooks()
        fake.events = [event("i1", series="s1")]
        connect(auth_client)
        series = CalendarEventSeries.objects.get(user=user)
        habit = make_habit(user, TODAY, unit="hours")
        Habit.objects.filter(id=habit.id).update(link_type="calendar", calendar_series_id=series.id)
        end_connection_on_deletion(user)
        assert fake.revoked and not CalendarConnection.objects.exists()
        habit.refresh_from_db()
        # A cancelled deletion finds the habit with its history and the broken link (R14).
        assert habit.calendar_link_broken and habit.link_type == "calendar"


class TestSync:
    def test_incremental_sync_and_series_removal(self, auth_client, user, fake):
        fake.events = [event("i1", series="s1"), event("one")]
        connect(auth_client)
        series = CalendarEventSeries.objects.get(external_id="s1")
        habit = make_habit(user, TODAY, unit="hours")
        Habit.objects.filter(id=habit.id).update(link_type="calendar", calendar_series_id=series.id)
        broken = []

        def handler(sender, habit, **kw):
            broken.append(habit.id)

        calendar_link_broken.connect(handler)
        try:
            fake.events = [{"id": "i1", "status": "cancelled", "recurringEventId": "s1"}]
            assert sync_connection(CalendarConnection.objects.get(user=user))
        finally:
            calendar_link_broken.disconnect(handler)
        series.refresh_from_db()
        habit.refresh_from_db()
        assert not series.is_active and habit.calendar_link_broken and broken == [habit.id]

    def test_expired_sync_token_triggers_a_full_resync(self, auth_client, user, fake):
        fake.events = [event("i1", series="s1")]
        connect(auth_client)
        fake.expired = True
        fake.full_events = [event("i9", series="s9")]
        assert sync_connection(CalendarConnection.objects.get(user=user))
        assert set(CalendarEventSeries.objects.values_list("external_id", flat=True)) == {"s9"}

    def test_invalid_grant_needs_reauthorization(self, auth_client, user, fake):
        connect(auth_client)
        connection = CalendarConnection.objects.get(user=user)
        connection.token_expires_at = datetime.now(UTC) - timedelta(minutes=1)
        connection.save()
        fake.fail = "invalid_grant"
        seen = []

        def handler(sender, connection, code, **kw):
            seen.append(code)

        calendar_sync_error.connect(handler)
        try:
            assert sync_connection(connection) is False
        finally:
            calendar_sync_error.disconnect(handler)
        connection.refresh_from_db()
        assert (connection.status, connection.last_error, seen) == (
            "error",
            "invalid_grant",
            ["invalid_grant"],
        )

    def test_events_outside_the_window_are_not_cached(self, auth_client, user, fake):
        fake.events = [event("far", start=datetime.now(UTC) + timedelta(days=90))]
        connect(auth_client)
        assert not CalendarEventInstance.objects.exists()


class TestSourcesSeriesEvents:
    def test_excluding_a_source_deletes_its_cache_and_breaks_links(self, auth_client, user, fake):
        fake.events = [event("i1", series="s1")]
        connect(auth_client)
        source = CalendarSource.objects.get(is_primary=True)
        series = CalendarEventSeries.objects.get()
        habit = make_habit(user, TODAY, unit="hours")
        Habit.objects.filter(id=habit.id).update(link_type="calendar", calendar_series_id=series.id)
        listing = auth_client.get("/api/v1/integrations/calendar/sources").json()
        assert listing["count"] == 2
        response = auth_client.patch(
            f"/api/v1/integrations/calendar/sources/{source.id}", {"included": False}
        )
        assert response.status_code == 200 and response.json()["included"] is False
        assert not CalendarEventSeries.objects.exists()
        habit.refresh_from_db()
        assert habit.calendar_link_broken

    def test_series_and_events_listing(self, auth_client, user, fake):
        fake.events = [
            event("i1", series="s1"),
            event("i2", series="s1", start=datetime.now(UTC) + timedelta(days=1)),
        ]
        connect(auth_client)
        series = auth_client.get("/api/v1/calendar/series").json()
        assert (
            series["count"] == 1
            and series["results"][0]["is_recurring"]
            and series["results"][0]["next_instance"]
        )
        today = TODAY if datetime.now(UTC).date() <= TODAY else datetime.now(UTC).date()
        events = auth_client.get(
            "/api/v1/calendar/events",
            {"from": str(today - timedelta(days=1)), "to": str(today + timedelta(days=3))},
        )
        assert events.status_code == 200 and len(events.json()) == 2
        too_long = auth_client.get(
            "/api/v1/calendar/events", {"from": str(today), "to": str(today + timedelta(days=70))}
        )
        assert too_long.status_code == 400

    def test_habit_can_link_to_an_active_series(self, auth_client, user, fake):
        fake.events = [event("i1", series="s1")]
        connect(auth_client)
        series = CalendarEventSeries.objects.get()
        payload = {
            "kind": "positive",
            "title": "Deep work",
            "link_type": "calendar",
            "unit": "hours",
            "minimum": 2,
            "frequency": "daily",
            "calendar_series": str(series.id),
        }
        created = auth_client.post("/api/v1/habits", payload)
        assert created.status_code == 201
        assert created.json()["calendar_series_detail"]["title"] == "Focus block"
        payload["calendar_series"] = None
        assert (
            auth_client.post("/api/v1/habits", payload).json()["code"] == "calendar_series_invalid"
        )

    def test_another_users_source_answers_404(self, auth_client, other_user):
        connection = CalendarConnection.objects.create(user=other_user, access_token="x")
        source = CalendarSource.objects.create(
            user=other_user, connection=connection, external_id="c", name="c"
        )
        assert (
            auth_client.patch(
                f"/api/v1/integrations/calendar/sources/{source.id}", {"included": True}
            ).status_code
            == 404
        )
        assert auth_client.get("/api/v1/integrations/calendar/sources").status_code == 404

    def test_manual_sync_is_queued(self, auth_client, fake):
        connect(auth_client)
        assert auth_client.post("/api/v1/integrations/calendar/sync").status_code == 202


def test_r12_sources_count_the_events_of_this_week(auth_client, user):
    from core.periods import week_start
    from core.time import local_midnight, local_today

    connection = CalendarConnection.objects.create(user=user, access_token="x")
    source = CalendarSource.objects.create(
        user=user, connection=connection, external_id="c", name="Work", included=True
    )
    hidden = CalendarSource.objects.create(
        user=user, connection=connection, external_id="h", name="Hidden", included=False
    )
    active = CalendarEventSeries.objects.create(
        user=user, source=source, external_id="a", title="A"
    )
    gone = CalendarEventSeries.objects.create(
        user=user, source=source, external_id="g", title="G", is_active=False
    )
    other = CalendarEventSeries.objects.create(user=user, source=hidden, external_id="o", title="O")
    begin = local_midnight(user, week_start(local_today(user), user.week_start_day))

    def instance(series, key, start, **extra):
        CalendarEventInstance.objects.create(
            user=user,
            series=series,
            external_id=key,
            start_at=start,
            end_at=start + timedelta(hours=1),
            **extra,
        )

    instance(active, "1", begin + timedelta(hours=9))
    instance(active, "2", begin + timedelta(days=6, hours=9))
    instance(active, "3", begin - timedelta(minutes=30))  # overlaps the first minutes
    instance(active, "4", begin + timedelta(days=7, hours=1))  # next week
    instance(active, "5", begin + timedelta(days=1), status="cancelled")
    instance(gone, "6", begin + timedelta(days=2))
    instance(other, "7", begin + timedelta(days=2))
    listing = auth_client.get("/api/v1/integrations/calendar/sources").json()["results"]
    counts = {row["name"]: row["events_this_week"] for row in listing}
    assert counts == {"Work": 3, "Hidden": 0}
