import pytest

pytestmark = pytest.mark.django_db


def test_health_is_public_and_minimal(api_client, django_assert_num_queries):
    with django_assert_num_queries(0):
        response = api_client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_enums_are_public_and_cacheable(api_client):
    response = api_client.get("/api/v1/meta/enums")
    assert response.status_code == 200
    body = response.json()
    assert body["units"] == ["check", "times", "minutes", "hours", "liters", "milliliters", "grams"]
    assert body["milestone_thresholds"] == [7, 14, 30, 90, 180, 365]
    assert body["gamification"] == {
        "coins_per_minimum": 5,
        "coins_per_target": 5,
        "streak_freeze_price": 100,
        "streak_freeze_window_hours": 48,
        "streak_freeze_max_available": 3,
    }
    assert body["category_colors"] == [
        "blue",
        "indigo",
        "violet",
        "fuchsia",
        "rose",
        "orange",
        "amber",
        "lime",
        "green",
        "teal",
        "cyan",
        "slate",
    ]
    assert (body["limits"]["checkin_label_max"], body["limits"]["quick_adds_max"]) == (24, 4)
    assert body["privacy_policy_version"] == "1"
    assert response["Cache-Control"] == "public, max-age=3600"
