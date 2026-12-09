"""Billing resources of the internal API: plans, subscriptions and payments.

Mikairo charges nobody yet, so subscriptions and payments are always empty
pages; the capabilities are declared anyway so Lúmina OS reads them today and
reports zero revenue instead of "no data". When billing ships, these two
selectors read its tables and nothing else changes for the caller.

A catalog plan with prices on several intervals (Pro: month and year) becomes
one contract `Plan` per interval, coded `<plan>_<interval>`, because a contract
plan has a single `billing_interval`.
"""

from decimal import Decimal
from typing import Any

from catalog.models import BillingInterval, CatalogPlan, PlanStatus, PricingMode
from commercial.selectors.api import _decode

RECURRING = (BillingInterval.MONTH, BillingInterval.YEAR)


def _minor(amount: Decimal) -> int:
    return int((amount * 100).to_integral_value())


def plan_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    plans = (
        CatalogPlan.objects.exclude(status=PlanStatus.DRAFT)
        .prefetch_related("prices")
        .order_by("sort_order", "code")
    )
    for plan in plans:
        name = plan.name.get("en") or plan.name.get("es") or plan.code
        active = plan.status == PlanStatus.ACTIVE
        custom = plan.pricing_mode == PricingMode.CUSTOM
        prices = [p for p in plan.prices.all() if p.interval in RECURRING]
        paid = plan.pricing_mode in (PricingMode.PAID, PricingMode.CUSTOM) and any(
            p.amount > 0 for p in prices
        )
        if not paid:
            rows.append(_plan(plan.code, name, False, active, None, [], custom))
            continue
        intervals = sorted({p.interval for p in prices}, key=RECURRING.index)
        for interval in intervals:
            money = [
                {"amount_minor": _minor(p.amount), "currency": p.currency}
                for p in sorted(prices, key=lambda p: p.currency)
                if p.interval == interval
            ]
            code = plan.code if len(intervals) == 1 else f"{plan.code}_{interval}"
            rows.append(_plan(code, name, True, active, interval, money, custom))
    return rows


def _plan(code, name, is_paid, active, interval, prices, custom) -> dict[str, Any]:
    return {
        "code": code,
        "name": name,
        "is_paid": is_paid,
        "active": active,
        "billing_interval": interval,
        "interval_count": 1 if interval else None,
        "prices": prices,
        "custom_pricing": custom,
    }


def subscription_page(*, cursor: str | None, **_filters: Any) -> tuple[list, None, bool]:
    if cursor:
        _decode(cursor)
    return [], None, False


def payment_page(*, cursor: str | None, **_filters: Any) -> tuple[list, None, bool]:
    if cursor:
        _decode(cursor)
    return [], None, False
