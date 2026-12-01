"""Coins (R18) and streak freezes (R19)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.test import override_settings

from core.time import local_today
from gamification.models import CoinTransaction, FreezeStatus, StreakFreeze
from gamification.services.coins import purchase_freeze
from tracking.models import HabitLog, PeriodResult
from tracking.services.evaluation import evaluate_habit
from tracking.tests.helpers import log, make_habit

pytestmark = pytest.mark.django_db
PURCHASE = "/api/v1/store/streak-freezes/purchase"


@pytest.fixture
def today(user):
    return local_today(user)


@pytest.fixture
def water(user, today):
    return make_habit(user, today - timedelta(days=4), minimum=Decimal("1.5"), target=Decimal("2"))


def balance(user):
    user.refresh_from_db()
    return user.coin_balance


class TestCoins:
    def test_minimum_and_target_each_earn_coins_once(self, user, water, today):
        log(water, today - timedelta(days=1), 2)
        log(water, today - timedelta(days=2), 1.5)
        evaluate_habit(water)
        evaluate_habit(water)
        assert balance(user) == 15
        assert CoinTransaction.objects.filter(user=user).count() == 3

    def test_retroactive_edit_adjusts_without_going_negative(self, user, water, today):
        entry = log(water, today - timedelta(days=1), 2)
        evaluate_habit(water)
        assert balance(user) == 10
        HabitLog.objects.filter(id=entry.id).update(value=Decimal("1"))
        evaluate_habit(water)
        assert balance(user) == 0
        reasons = sorted(CoinTransaction.objects.filter(user=user).values_list("reason", flat=True))
        assert reasons == ["adjustment", "adjustment", "minimum_met", "target_met"]
        HabitLog.objects.filter(id=entry.id).update(value=Decimal("2"))
        evaluate_habit(water)
        assert balance(user) == 10

    def test_wallet_and_transactions(self, auth_client, user, water, today):
        log(water, today - timedelta(days=1), 2)
        evaluate_habit(water)
        wallet = auth_client.get("/api/v1/wallet").json()
        assert wallet == {
            "balance": 10,
            "available_freezes": 0,
            "streak_freeze_price": 100,
            "streak_freeze_max_available": 3,
            "coins_per_minimum": 5,
            "coins_per_target": 5,
        }
        page = auth_client.get("/api/v1/wallet/transactions").json()
        assert set(page) == {"next", "previous", "results"} and len(page["results"]) == 2


class TestPurchase:
    def test_needs_enough_coins(self, auth_client):
        response = auth_client.post(PURCHASE, HTTP_IDEMPOTENCY_KEY="buy-00000001")
        assert response.status_code == 422 and response.json()["code"] == "insufficient_coins"

    def test_purchase_is_idempotent(self, auth_client, user):
        user.coin_balance = 250
        user.save()
        first = auth_client.post(PURCHASE, HTTP_IDEMPOTENCY_KEY="buy-00000002")
        replay = auth_client.post(PURCHASE, HTTP_IDEMPOTENCY_KEY="buy-00000002")
        assert first.status_code == 201 and replay.status_code == 201
        assert first.json()["wallet"]["balance"] == 150
        assert first.json()["wallet"]["available_freezes"] == 1
        assert StreakFreeze.objects.filter(user=user).count() == 1 and balance(user) == 150

    def test_requires_the_idempotency_key(self, auth_client):
        assert auth_client.post(PURCHASE).json()["code"] == "idempotency_key_required"


class TestApplyFreeze:
    def url(self, habit):
        return f"/api/v1/habits/{habit.id}/streak-freeze"

    def test_protects_a_failed_period_and_keeps_the_streak(self, auth_client, user, water, today):
        log(water, today - timedelta(days=3), 2)
        log(water, today - timedelta(days=1), 2)
        evaluate_habit(water)
        user.coin_balance = 100
        user.save()
        purchase_freeze(user, "k-1")
        failed = today - timedelta(days=2)
        response = auth_client.post(self.url(water), {"period_start": str(failed)})
        assert response.status_code == 200, response.json()
        body = response.json()
        assert body["period"]["protected_by_freeze"] is True
        assert body["freeze"]["status"] == "used" and body["current_streak"] == 3
        again = auth_client.post(self.url(water), {"period_start": str(failed)})
        assert again.status_code == 409 and again.json()["code"] == "period_already_protected"
        assert not CoinTransaction.objects.filter(period_start=failed).exists()

    def test_error_cases(self, auth_client, user, water, today):
        log(water, today - timedelta(days=1), 2)
        evaluate_habit(water)

        def post(day):
            return auth_client.post(self.url(water), {"period_start": str(day)})

        assert post(today).json()["code"] == "period_not_closed"
        assert post(today - timedelta(days=1)).json()["code"] == "period_not_failed"
        assert post(today - timedelta(days=2)).json()["code"] == "freeze_not_available"
        StreakFreeze.objects.create(user=user, status=FreezeStatus.AVAILABLE)
        assert post(today - timedelta(days=4)).json()["code"] == "freeze_window_closed"

    @override_settings(STREAK_FREEZE_WINDOW_HOURS=0)
    def test_window_follows_the_setting(self, auth_client, user, water, today):
        evaluate_habit(water)
        StreakFreeze.objects.create(user=user)
        response = auth_client.post(
            self.url(water), {"period_start": str(today - timedelta(days=1))}
        )
        assert response.json()["code"] == "freeze_window_closed"

    def test_another_users_habit_answers_404(self, auth_client, other_user, today):
        theirs = make_habit(other_user, today - timedelta(days=3))
        response = auth_client.post(
            self.url(theirs), {"period_start": str(today - timedelta(days=1))}
        )
        assert response.status_code == 404


def test_frozen_period_earns_nothing(user, water, today):
    evaluate_habit(water)
    result = PeriodResult.objects.get(habit=water, period_start=today - timedelta(days=1))
    result.protected_by_freeze = True
    result.met_minimum = True
    result.save()
    from gamification.services.coins import settle_period

    settle_period(result)
    assert balance(user) == 0


class TestFreezeLimit:
    def test_r19_purchase_at_the_limit_charges_nothing(self, auth_client, user):
        user.coin_balance = 1000
        user.save()
        for n in range(3):
            assert (
                auth_client.post(PURCHASE, HTTP_IDEMPOTENCY_KEY=f"buy-limit-{n}").status_code == 201
            )
        transactions = CoinTransaction.objects.filter(user=user).count()
        response = auth_client.post(PURCHASE, HTTP_IDEMPOTENCY_KEY="buy-limit-3")
        assert response.status_code == 422
        assert response.json()["code"] == "freeze_limit_reached"
        assert balance(user) == 700
        assert CoinTransaction.objects.filter(user=user).count() == transactions
        assert StreakFreeze.objects.filter(user=user, status=FreezeStatus.AVAILABLE).count() == 3

    def test_r19_replay_of_an_earlier_purchase_still_answers_201(self, auth_client, user):
        user.coin_balance = 1000
        user.save()
        first = auth_client.post(PURCHASE, HTTP_IDEMPOTENCY_KEY="buy-replay-0")
        for n in range(1, 3):
            auth_client.post(PURCHASE, HTTP_IDEMPOTENCY_KEY=f"buy-replay-{n}")
        replay = auth_client.post(PURCHASE, HTTP_IDEMPOTENCY_KEY="buy-replay-0")
        assert replay.status_code == 201 and replay.json() == first.json()
        assert StreakFreeze.objects.filter(user=user).count() == 3

    def test_r19_used_freezes_do_not_count(self, user):
        user.coin_balance = 1000
        user.save()
        StreakFreeze.objects.bulk_create(
            [StreakFreeze(user=user, status=FreezeStatus.USED) for _ in range(5)]
        )
        purchase_freeze(user, "k-used")
        assert StreakFreeze.objects.filter(user=user, status=FreezeStatus.AVAILABLE).count() == 1

    def test_r19_limit_follows_the_setting(self, auth_client, user):
        user.coin_balance = 1000
        user.save()
        with override_settings(STREAK_FREEZE_MAX_AVAILABLE=1):
            assert auth_client.post(PURCHASE, HTTP_IDEMPOTENCY_KEY="buy-set-0").status_code == 201
            refused = auth_client.post(PURCHASE, HTTP_IDEMPOTENCY_KEY="buy-set-1")
            assert refused.json()["code"] == "freeze_limit_reached"
            assert auth_client.get("/api/v1/wallet").json()["streak_freeze_max_available"] == 1
