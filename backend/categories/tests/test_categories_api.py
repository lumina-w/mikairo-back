import pytest

from categories.models import Category
from habits.models import Habit
from tracking.tests.helpers import TODAY, make_habit

pytestmark = pytest.mark.django_db
URL = "/api/v1/categories"


def create(client, **data):
    return client.post(URL, {"name": "Health", "color": "teal", **data})


def test_requires_a_session(api_client):
    assert api_client.get(URL).status_code == 401


def test_create_list_and_count_habits(auth_client, user):
    response = create(auth_client)
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {
        "id",
        "name",
        "color",
        "sort_order",
        "habits_count",
        "created_at",
        "updated_at",
    }
    habit = make_habit(user, TODAY)
    habit.category_id = body["id"]
    habit.save()
    listing = auth_client.get(URL).json()
    assert listing["count"] == 1 and listing["results"][0]["habits_count"] == 1
    assert {"count", "next", "previous", "results"} == set(listing)


def test_name_is_unique_per_user_case_insensitive(auth_client, other_user):
    create(auth_client)
    response = create(auth_client, name="  health ")
    assert response.status_code == 409
    assert response.json()["code"] == "duplicate_name"
    Category.objects.create(user=other_user, name="Work", color="blue")
    assert create(auth_client, name="Work").status_code == 201


def test_color_must_be_a_palette_code(auth_client):
    response = create(auth_client, color="#ff0000")
    assert response.status_code == 400 and "color" in response.json()["errors"]


def test_update_and_stale_update(auth_client):
    category = create(auth_client).json()
    ok = auth_client.patch(
        f"{URL}/{category['id']}", {"color": "blue", "updated_at": category["updated_at"]}
    )
    assert ok.status_code == 200 and ok.json()["color"] == "blue"
    stale = auth_client.patch(
        f"{URL}/{category['id']}", {"color": "rose", "updated_at": category["updated_at"]}
    )
    assert stale.status_code == 409 and stale.json()["code"] == "stale_update"


def test_delete_reassigns_or_uncategorizes(auth_client, user):
    first = create(auth_client).json()
    second = create(auth_client, name="Mind").json()
    habit = make_habit(user, TODAY)
    habit.category_id = first["id"]
    habit.save()
    assert auth_client.delete(f"{URL}/{first['id']}?reassign_to={second['id']}").status_code == 204
    habit.refresh_from_db()
    assert str(habit.category_id) == second["id"]
    assert auth_client.delete(f"{URL}/{second['id']}").status_code == 204
    habit.refresh_from_db()
    assert habit.category_id is None
    assert auth_client.get(URL).json()["count"] == 0
    assert Category.objects.filter(deleted_at__isnull=False).count() == 2


def test_delete_with_a_foreign_reassign_target_is_refused(auth_client, other_user):
    mine = create(auth_client).json()
    theirs = Category.objects.create(user=other_user, name="X", color="rose")
    response = auth_client.delete(f"{URL}/{mine['id']}?reassign_to={theirs.id}")
    assert response.status_code == 400 and "reassign_to" in response.json()["errors"]


def test_deleted_name_can_be_reused(auth_client):
    first = create(auth_client).json()
    auth_client.delete(f"{URL}/{first['id']}")
    assert create(auth_client).status_code == 201


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_another_users_category_answers_404(auth_client, other_user, method):
    theirs = Category.objects.create(user=other_user, name="Private", color="rose")
    response = getattr(auth_client, method)(
        f"{URL}/{theirs.id}", {"color": "blue"} if method == "patch" else None
    )
    assert response.status_code == 404
    theirs.refresh_from_db()
    assert theirs.color == "rose" and theirs.deleted_at is None


def test_change_seq_moves_on_every_write(auth_client, user):
    category = create(auth_client).json()
    first = Category.objects.get(id=category["id"]).change_seq
    auth_client.patch(f"{URL}/{category['id']}", {"sort_order": 3})
    assert Category.objects.get(id=category["id"]).change_seq > first
    habit = make_habit(user, TODAY)
    habit.category_id = category["id"]
    habit.save()
    before = Habit.objects.get(id=habit.id).change_seq
    auth_client.delete(f"{URL}/{category['id']}")
    assert Habit.objects.get(id=habit.id).change_seq > before


def test_removed_colors_are_refused(auth_client):
    for color in ("red", "yellow", "pink"):
        response = auth_client.post(URL, {"name": f"C {color}", "color": color}, format="json")
        assert response.status_code == 400 and "color" in response.json()["errors"]


def test_migration_remaps_removed_colors_and_bumps_change_seq(user):
    import importlib
    from types import SimpleNamespace

    from django.apps import apps
    from django.db import connection

    rows = {
        old: Category.objects.create(user=user, name=f"Old {old}", color=old)
        for old in ("red", "yellow", "pink", "blue")
    }
    before = {old: row.change_seq for old, row in rows.items()}
    module = importlib.import_module("categories.migrations.0002_remap_removed_category_colors")
    module.remap_colors(apps, SimpleNamespace(connection=connection))
    after = {old: Category.objects.get(id=row.id) for old, row in rows.items()}
    assert {old: row.color for old, row in after.items()} == {
        "red": "rose",
        "yellow": "indigo",
        "pink": "fuchsia",
        "blue": "blue",
    }
    assert all(after[old].change_seq > before[old] for old in ("red", "yellow", "pink"))
    assert after["blue"].change_seq == before["blue"]
