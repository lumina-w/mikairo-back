"""Dates in the user's timezone (R1). Never compute "today" without it."""

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from django.utils import timezone


def user_zone(user: Any) -> ZoneInfo:
    return ZoneInfo(getattr(user, "timezone", None) or "UTC")


def local_today(user: Any, now: datetime | None = None) -> date:
    return (now or timezone.now()).astimezone(user_zone(user)).date()


def local_date_of(user: Any, instant: datetime) -> date:
    return instant.astimezone(user_zone(user)).date()


def local_midnight(user: Any, day: date) -> datetime:
    """UTC instant of the user's local midnight that starts `day`."""
    return datetime.combine(day, datetime.min.time(), tzinfo=user_zone(user)).astimezone(
        ZoneInfo("UTC")
    )


def daterange(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]
