"""Coins (R18) and streak freezes (R19)."""

import re
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.errors import ApiError
from core.models import lock_change_seq
from core.time import local_midnight
from gamification.models import CoinReason, CoinTransaction, FreezeStatus, StreakFreeze
from habits.models import Habit
from tracking.models import PeriodResult
from tracking.services.evaluation import evaluate_habit


def _locked_user(user_id: Any) -> Any:
    return get_user_model().objects.select_for_update().get(id=user_id)


def _record(user: Any, amount: int, reason: str, key: str, **links: Any) -> CoinTransaction | None:
    """Write one transaction and move the cached balance; never below zero."""
    if amount < 0:
        amount = -min(-amount, user.coin_balance)
    if amount == 0:
        return None
    user.coin_balance += amount
    user.save(update_fields=["coin_balance", "updated_at"])
    return CoinTransaction.objects.create(
        user=user,
        amount=amount,
        reason=reason,
        idempotency_key=key,
        balance_after=user.coin_balance,
        **links,
    )


def desired_coins(result: PeriodResult) -> dict[str, int]:
    """Coins a closed period deserves; frozen periods earn nothing."""
    if result.protected_by_freeze:
        return {CoinReason.MINIMUM_MET: 0, CoinReason.TARGET_MET: 0}
    return {
        CoinReason.MINIMUM_MET: settings.COINS_PER_MINIMUM if result.met_minimum else 0,
        CoinReason.TARGET_MET: settings.COINS_PER_TARGET if result.met_target else 0,
    }


@transaction.atomic
def settle_period(result: PeriodResult) -> None:
    """Bring the coins of one period to what it deserves (idempotent)."""
    user = _locked_user(result.user_id)
    for reason, wanted in desired_coins(result).items():
        prefix = f"{result.habit_id}:{result.period_start}:{reason}"
        existing = CoinTransaction.objects.filter(
            user=user, idempotency_key__regex=rf"^(earn|adjust):{re.escape(prefix)}(:[0-9]+)?$"
        )
        net = existing.aggregate(total=Sum("amount"))["total"] or 0
        diff = wanted - net
        if diff == 0:
            continue
        kind = "earn" if diff > 0 else "adjust"
        key = f"{kind}:{prefix}" if not existing.exists() else f"{kind}:{prefix}:{existing.count()}"
        _record(
            user,
            diff,
            reason if diff > 0 else CoinReason.ADJUSTMENT,
            key,
            habit_id=result.habit_id,
            period_start=result.period_start,
        )


def on_period_evaluated(
    sender: Any, result: PeriodResult, previous: Any = None, **kwargs: Any
) -> None:
    settle_period(result)


def wallet(user: Any) -> dict[str, Any]:
    return {
        "balance": user.coin_balance,
        "available_freezes": StreakFreeze.objects.filter(
            user=user, status=FreezeStatus.AVAILABLE
        ).count(),
        "streak_freeze_price": settings.STREAK_FREEZE_PRICE,
        "streak_freeze_max_available": settings.STREAK_FREEZE_MAX_AVAILABLE,
        "coins_per_minimum": settings.COINS_PER_MINIMUM,
        "coins_per_target": settings.COINS_PER_TARGET,
    }


@transaction.atomic
def purchase_freeze(user: Any, key: str) -> StreakFreeze:
    """Charge the price for one available freeze (R19).

    The user row lock serializes purchases, so the limit of
    `STREAK_FREEZE_MAX_AVAILABLE` holds under concurrency. A refused
    purchase writes nothing: no transaction, no freeze.
    """
    locked = _locked_user(user.id)
    price = settings.STREAK_FREEZE_PRICE
    held = StreakFreeze.objects.filter(user=locked, status=FreezeStatus.AVAILABLE).count()
    if held >= settings.STREAK_FREEZE_MAX_AVAILABLE:
        raise ApiError(
            422,
            "freeze_limit_reached",
            _("You already hold the maximum number of streak freezes."),
            extra={"max_available": settings.STREAK_FREEZE_MAX_AVAILABLE},
        )
    if locked.coin_balance < price:
        raise ApiError(422, "insufficient_coins", _("You do not have enough coins."))
    freeze = StreakFreeze.objects.create(user=locked)
    _record(
        locked, -price, CoinReason.STREAK_FREEZE_PURCHASE, f"purchase:{key}", streak_freeze=freeze
    )
    user.coin_balance = locked.coin_balance
    return freeze


def apply_freeze(
    user: Any, habit: Habit, period_start: Any
) -> tuple[PeriodResult, StreakFreeze, int]:
    """R19: protect a closed, failed period within the window after it closed."""
    with transaction.atomic():
        lock_change_seq()  # before the row locks (ADR 0013, lock order)
        result = (
            PeriodResult.objects.select_for_update()
            .filter(habit=habit, period_start=period_start)
            .first()
        )
        if result is None:
            raise ApiError(422, "period_not_closed", _("That period is not closed yet."))
        if result.protected_by_freeze:
            raise ApiError(409, "period_already_protected", _("That period is already protected."))
        if result.met_minimum:
            raise ApiError(422, "period_not_failed", _("Only a failed period can be protected."))
        closed_at = local_midnight(user, result.period_end + timedelta(days=1))
        if timezone.now() > closed_at + timedelta(hours=settings.STREAK_FREEZE_WINDOW_HOURS):
            raise ApiError(
                422, "freeze_window_closed", _("The time to protect that period has passed.")
            )
        freeze = (
            StreakFreeze.objects.select_for_update()
            .filter(user=user, status=FreezeStatus.AVAILABLE)
            .first()
        )
        if freeze is None:
            raise ApiError(422, "freeze_not_available", _("Buy a streak freeze first."))
        freeze.status = FreezeStatus.USED
        freeze.used_on_habit = habit
        freeze.used_for_period_start = result.period_start
        freeze.used_at = timezone.now()
        freeze.save()
        result.protected_by_freeze = True
        result.save(update_fields=["protected_by_freeze", "updated_at"])
    habit = evaluate_habit(habit)
    result.refresh_from_db()
    return result, freeze, habit.current_streak


def export_transactions(user: Any) -> list[dict[str, Any]]:
    return [
        {
            "amount": t.amount,
            "reason": t.reason,
            "habit": str(t.habit_id or ""),
            "period_start": t.period_start,
            "balance_after": t.balance_after,
            "created_at": t.created_at,
        }
        for t in CoinTransaction.objects.filter(user=user).order_by("created_at")
    ]


def export_freezes(user: Any) -> list[dict[str, Any]]:
    return [
        {
            "id": str(f.id),
            "status": f.status,
            "purchased_at": f.purchased_at,
            "used_on_habit": str(f.used_on_habit_id or ""),
            "used_for_period_start": f.used_for_period_start,
        }
        for f in StreakFreeze.objects.filter(user=user).order_by("purchased_at")
    ]
