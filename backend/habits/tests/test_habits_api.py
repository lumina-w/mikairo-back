from datetime import timedelta
from decimal import Decimal

import pytest

from categories.models import Category
from core.time import local_today
from habits.models import Habit, HabitConfigVersion, Reminder
from habits.services.habits import apply_due_configs

pytestmark = pytest.mark.django_db
URL = "/api/v1/habits"

WATER = {
    "kind": "positive",
    "title": "Drink water",
    "link_type": "free",
    "unit": "liters",
    "minimum": 1.5,
    "target": 2,
    "frequency": "daily",
    "reminders": [{"local_time": "09:00"}],
}

HABIT_FIELDS = {
    "id",
    "category",
    "kind",
    "title",
    "description",
    "link_type",
    "calendar_series",
    "calendar_series_detail",
    "calendar_link_broken",
    "unit",
    "minimum",
    "target",
    "frequency",
    "schedule_days",
    "times_per_period",
    "checkins_per_day",
    "checkin_labels",
    "quick_adds",
    "keep_logging",
    "scheduled_config",
    "status",
    "archived_at",
    "archived_reason",
    "current_streak",
    "best_streak",
    "sort_order",
    "reminders_count",
    "created_at",
    "updated_at",
}


NEGATIVE = {"kind": "negative", "title": "Quit sugar", "link_type": "free", "frequency": "daily"}


def create(client, **overrides):
    return client.post(URL, {**WATER, **overrides})


class TestCreate:
    def test_requires_a_session(self, api_client):
        assert api_client.post(URL, WATER).status_code == 401

    def test_creates_with_reminders_and_first_version(self, auth_client, user):
        response = create(auth_client)
        assert response.status_code == 201
        body = response.json()
        assert set(body) == HABIT_FIELDS
        assert (
            body["minimum"] == 1.5
            and body["reminders_count"] == 1
            and body["scheduled_config"] is None
        )
        habit = Habit.objects.get(id=body["id"])
        assert habit.start_date == local_today(user)
        assert HabitConfigVersion.objects.filter(habit=habit).count() == 1

    def test_negative_habit_defaults(self, auth_client):
        body = auth_client.post(URL, NEGATIVE).json()
        assert (body["unit"], body["minimum"], body["checkins_per_day"]) == ("check", None, 1)

    @pytest.mark.parametrize(
        ("overrides", "field", "code"),
        [
            ({"target": 1}, "target", "target_below_minimum"),
            ({"minimum": None}, "minimum", "required"),
            ({"minimum": 0}, "minimum", "min_value"),
            ({"checkins_per_day": 3}, "checkins_per_day", "checkins_require_check_unit"),
            ({"times_per_period": 3}, "times_per_period", "not_allowed_for_frequency"),
            (
                {"frequency": "weekly", "schedule_days": [1]},
                "schedule_days",
                "not_allowed_for_frequency",
            ),
            ({"frequency": "weekly", "times_per_period": 8}, "times_per_period", "out_of_range"),
            (
                {"kind": "negative", "unit": "minutes", "minimum": None, "target": None},
                "unit",
                "negative_requires_check",
            ),
            (
                {"kind": "negative", "unit": "check", "target": None},
                "minimum",
                "not_allowed_for_negative",
            ),
            ({"unit": "check", "minimum": 3, "target": None}, "minimum", "minimum_above_checkins"),
            ({"title": "x" * 61}, "title", "max_length"),
            ({"schedule_days": [0]}, "schedule_days", "min_value"),
        ],
    )
    def test_validation(self, auth_client, overrides, field, code):
        response = create(auth_client, **overrides)
        assert response.status_code == 400, response.json()
        errors = response.json()["errors"]
        assert any(e["code"] == code for e in errors.get(field, [])) or any(
            k.startswith(field) for k in errors
        ), errors

    def test_calendar_link_needs_a_connection(self, auth_client):
        response = create(auth_client, link_type="calendar", unit="hours", minimum=2, target=4)
        assert response.status_code == 422
        assert response.json()["code"] == "calendar_connection_required"

    def test_category_must_be_mine(self, auth_client, other_user):
        theirs = Category.objects.create(user=other_user, name="X", color="red")
        response = create(auth_client, category=str(theirs.id))
        assert response.status_code == 400 and "category" in response.json()["errors"]

    def test_user_and_server_fields_are_ignored(self, auth_client, other_user):
        body = create(
            auth_client, user=str(other_user.id), current_streak=99, status="archived"
        ).json()
        habit = Habit.objects.get(id=body["id"])
        assert (
            habit.user_id != other_user.id
            and habit.current_streak == 0
            and habit.status == "active"
        )


def _created_yesterday(habit_id):
    habit = Habit.objects.get(id=habit_id)
    habit.start_date -= timedelta(days=1)
    habit.save()


class TestUpdate:
    def test_changes_on_the_creation_day_apply_at_once(self, auth_client, user):
        habit = create(auth_client).json()
        body = auth_client.patch(
            f"{URL}/{habit['id']}", {"minimum": 2, "frequency": "weekly"}
        ).json()
        assert (body["minimum"], body["frequency"], body["scheduled_config"]) == (
            2.0,
            "weekly",
            None,
        )
        versions = HabitConfigVersion.objects.filter(habit_id=habit["id"])
        assert versions.count() == 1 and versions.get().frequency == "weekly"

    def test_rule_changes_are_scheduled_for_the_next_period(self, auth_client, user):
        habit = create(auth_client).json()
        _created_yesterday(habit["id"])
        response = auth_client.patch(f"{URL}/{habit['id']}", {"minimum": 2, "target": 2.5})
        body = response.json()
        assert response.status_code == 200
        assert body["minimum"] == 1.5
        assert body["scheduled_config"]["minimum"] == 2.0
        assert body["scheduled_config"]["effective_from"] == str(
            local_today(user) + timedelta(days=1)
        )

    def test_frequency_change_starts_on_the_next_boundary(self, auth_client, user):
        habit = create(auth_client).json()
        _created_yesterday(habit["id"])
        body = auth_client.patch(f"{URL}/{habit['id']}", {"frequency": "monthly"}).json()
        effective = body["scheduled_config"]["effective_from"]
        assert effective.endswith("-01")

    def test_reverting_cancels_the_scheduled_version(self, auth_client):
        habit = create(auth_client).json()
        _created_yesterday(habit["id"])
        auth_client.patch(f"{URL}/{habit['id']}", {"minimum": 2})
        body = auth_client.patch(f"{URL}/{habit['id']}", {"minimum": 1.5}).json()
        assert body["scheduled_config"] is None

    def test_scheduled_version_applies_when_its_period_starts(self, auth_client, user):
        habit_id = create(auth_client).json()["id"]
        _created_yesterday(habit_id)
        auth_client.patch(f"{URL}/{habit_id}", {"minimum": 2})
        assert apply_due_configs(user, local_today(user) + timedelta(days=1)) == 1
        assert Habit.objects.get(id=habit_id).minimum == Decimal("2.00")

    def test_title_applies_at_once_and_kind_is_immutable(self, auth_client):
        habit = create(auth_client).json()
        body = auth_client.patch(
            f"{URL}/{habit['id']}", {"title": "Water", "kind": "negative"}
        ).json()
        assert body["title"] == "Water" and body["kind"] == "positive"

    def test_invalid_merged_config_is_refused(self, auth_client):
        habit = create(auth_client).json()
        response = auth_client.patch(f"{URL}/{habit['id']}", {"target": 1})
        assert response.status_code == 400 and "target" in response.json()["errors"]

    def test_stale_update(self, auth_client):
        habit = create(auth_client).json()
        auth_client.patch(f"{URL}/{habit['id']}", {"title": "A"})
        stale = auth_client.patch(
            f"{URL}/{habit['id']}", {"title": "B", "updated_at": habit["updated_at"]}
        )
        assert stale.status_code == 409


class TestListArchiveDelete:
    def test_filters(self, auth_client):
        create(auth_client)
        auth_client.post(URL, NEGATIVE)
        assert auth_client.get(URL, {"kind": "negative"}).json()["count"] == 1
        assert auth_client.get(URL, {"search": "water"}).json()["count"] == 1
        assert auth_client.get(URL, {"category": "none"}).json()["count"] == 2
        assert auth_client.get(URL, {"status": "archived"}).json()["count"] == 0
        assert auth_client.get(URL, {"kind": "other"}).status_code == 400

    def test_archive_and_unarchive(self, auth_client):
        habit = create(auth_client).json()
        archived = auth_client.post(f"{URL}/{habit['id']}/archive").json()
        assert (archived["status"], archived["archived_reason"]) == ("archived", "manual")
        active = auth_client.post(f"{URL}/{habit['id']}/unarchive").json()
        assert (active["status"], active["archived_reason"]) == ("active", None)

    def test_soft_delete_hides_the_habit(self, auth_client):
        habit = create(auth_client).json()
        assert auth_client.delete(f"{URL}/{habit['id']}").status_code == 204
        assert auth_client.get(f"{URL}/{habit['id']}").status_code == 404
        assert auth_client.get(URL).json()["count"] == 0
        assert Habit.objects.filter(id=habit["id"], deleted_at__isnull=False).exists()

    @pytest.mark.parametrize(
        ("method", "suffix"),
        [
            ("get", ""),
            ("patch", ""),
            ("delete", ""),
            ("post", "/archive"),
            ("post", "/unarchive"),
            ("get", "/reminders"),
            ("post", "/reminders"),
            ("get", "/stats"),
            ("get", "/history"),
        ],
    )
    def test_another_users_habit_answers_404(self, auth_client, other_user, method, suffix):
        from tracking.tests.helpers import TODAY, make_habit

        theirs = make_habit(other_user, TODAY)
        data = {"local_time": "08:00"} if suffix == "/reminders" else {"title": "x"}
        response = getattr(auth_client, method)(
            f"{URL}/{theirs.id}{suffix}", data if method != "get" else None
        )
        assert response.status_code == 404
        theirs.refresh_from_db()
        assert theirs.title == "Habit" and theirs.deleted_at is None and theirs.status == "active"


class TestReminders:
    def test_crud(self, auth_client):
        habit = create(auth_client, reminders=[]).json()
        created = auth_client.post(
            f"{URL}/{habit['id']}/reminders", {"local_time": "21:30", "days": [5, 1, 1]}
        )
        assert created.status_code == 201
        reminder = created.json()
        assert (reminder["local_time"], reminder["days"]) == ("21:30", [1, 5])
        listing = auth_client.get(f"{URL}/{habit['id']}/reminders").json()
        assert listing["count"] == 1
        updated = auth_client.patch(
            f"/api/v1/reminders/{reminder['id']}", {"enabled": False}
        ).json()
        assert updated["enabled"] is False
        assert auth_client.delete(f"/api/v1/reminders/{reminder['id']}").status_code == 204

    def test_time_format_and_limit(self, auth_client):
        habit = create(auth_client, reminders=[]).json()
        assert (
            auth_client.post(f"{URL}/{habit['id']}/reminders", {"local_time": "25:00"}).status_code
            == 400
        )
        for hour in range(10):
            auth_client.post(f"{URL}/{habit['id']}/reminders", {"local_time": f"{hour:02d}:00"})
        response = auth_client.post(f"{URL}/{habit['id']}/reminders", {"local_time": "23:00"})
        assert response.status_code == 400

    def test_another_users_reminder_answers_404(self, auth_client, other_user):
        from tracking.tests.helpers import TODAY, make_habit

        reminder = Reminder.objects.create(
            user=other_user, habit=make_habit(other_user, TODAY), local_time="08:00"
        )
        assert (
            auth_client.patch(f"/api/v1/reminders/{reminder.id}", {"enabled": False}).status_code
            == 404
        )
        assert auth_client.delete(f"/api/v1/reminders/{reminder.id}").status_code == 404


class TestPresentationFields:
    def test_labels_and_quick_adds_are_stored_and_served(self, auth_client):
        response = create(
            auth_client, checkin_labels=["  Morning ", "Night"], quick_adds=[0.25, 0.5]
        )
        body = response.json()
        assert response.status_code == 201
        assert body["checkin_labels"] == ["Morning", "Night"]
        assert body["quick_adds"] == [0.25, 0.5]
        assert body["keep_logging"] is True

    def test_defaults_are_null_and_keep_logging_true(self, auth_client):
        body = create(auth_client).json()
        assert (body["checkin_labels"], body["quick_adds"], body["keep_logging"]) == (
            None,
            None,
            True,
        )

    @pytest.mark.parametrize(
        "field,value",
        [
            ("checkin_labels", ["x" * 25]),
            ("checkin_labels", ["   "]),
            ("checkin_labels", ["a"] * 11),
            ("quick_adds", []),
            ("quick_adds", [1, 2, 3, 4, 5]),
            ("quick_adds", [0]),
            ("quick_adds", [-1]),
            ("quick_adds", [0.001]),
            ("quick_adds", [100000000]),
            ("quick_adds", [1, 1]),
        ],
    )
    def test_invalid_values_answer_field_errors(self, auth_client, field, value):
        response = auth_client.post(URL, {**WATER, field: value}, format="json")
        assert response.status_code == 400
        assert any(key.split(".")[0] == field for key in response.json()["errors"])

    def test_a_label_count_different_from_checkins_is_accepted(self, auth_client):
        response = create(
            auth_client,
            unit="check",
            minimum=2,
            target=3,
            checkins_per_day=3,
            checkin_labels=["One"],
        )
        assert response.status_code == 201

    def test_quick_adds_are_refused_on_negative_habits(self, auth_client):
        response = auth_client.post(URL, {**NEGATIVE, "quick_adds": [1]}, format="json")
        assert response.status_code == 400
        assert response.json()["errors"]["quick_adds"][0]["code"] == "not_allowed_for_negative"
        habit = auth_client.post(URL, NEGATIVE, format="json").json()
        patched = auth_client.patch(f"{URL}/{habit['id']}", {"quick_adds": [1]}, format="json")
        assert patched.status_code == 400 and "quick_adds" in patched.json()["errors"]
        cleared = auth_client.patch(f"{URL}/{habit['id']}", {"quick_adds": None}, format="json")
        assert cleared.status_code == 200

    def test_update_applies_at_once_without_a_new_version(self, auth_client, user):
        habit = create(auth_client).json()
        Habit.objects.filter(id=habit["id"]).update(
            start_date=local_today(user) - timedelta(days=3)
        )
        response = auth_client.patch(
            f"{URL}/{habit['id']}",
            {"checkin_labels": ["A"], "quick_adds": [1.5], "keep_logging": False},
            format="json",
        )
        body = response.json()
        assert (body["checkin_labels"], body["quick_adds"], body["keep_logging"]) == (
            ["A"],
            [1.5],
            False,
        )
        assert body["scheduled_config"] is None
        assert HabitConfigVersion.objects.filter(habit_id=habit["id"]).count() == 1

    def test_pull_and_export_carry_the_fields(self, auth_client, user):
        from habits.services.export import export_habits

        create(auth_client, checkin_labels=["A", "B"], quick_adds=[0.25, 0.5])
        changes = auth_client.get("/api/v1/sync/pull").json()["changes"]
        row = next(c["data"] for c in changes if c["entity"] == "habit")
        assert row["checkin_labels"] == ["A", "B"] and row["quick_adds"] == [0.25, 0.5]
        exported = export_habits(user)[0]
        assert exported["checkin_labels"] == "A;B"
        assert exported["quick_adds"] == "0.25;0.50"
        assert exported["keep_logging"] is True
