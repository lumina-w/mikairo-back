"""Daily activity counts (mikairo-docs `docs/api/internal-commercial.md`).

Qualifying actions: a `HabitLog` created or edited, a `FocusSession`
completed. A login alone does not count. Only counts leave this module.
"""

from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q

from focus.models import FocusSession, FocusStatus
from gamification.models import CoinReason, CoinTransaction
from imports.models import ImportJob, ImportStatus
from integrations.models import CalendarConnection, CalendarStatus
from tracking.models import HabitLog


def day_start(day: date) -> datetime:
    """Start of `day` in the reporting timezone, as an aware instant."""
    return datetime.combine(day, time.min, tzinfo=ZoneInfo(settings.COMMERCIAL_REPORTING_TIMEZONE))


def _window(day: date, days: int) -> tuple[datetime, datetime]:
    return day_start(day - timedelta(days=days - 1)), day_start(day + timedelta(days=1))


def _users(queryset: Any) -> set[Any]:
    return set(queryset.values_list("user_id", flat=True).distinct())


def _log_users(start: datetime, end: datetime) -> set[Any]:
    return _users(
        HabitLog.objects.filter(
            Q(created_at__gte=start, created_at__lt=end)
            | Q(updated_at__gte=start, updated_at__lt=end)
        )
    )


def _focus_users(start: datetime, end: datetime) -> set[Any]:
    return _users(
        FocusSession.objects.filter(
            status=FocusStatus.COMPLETED, ended_at__gte=start, ended_at__lt=end
        )
    )


def _active(day: date, days: int) -> set[Any]:
    start, end = _window(day, days)
    return _log_users(start, end) | _focus_users(start, end)


def _features(day: date) -> list[dict[str, Any]]:
    start_30, end = _window(day, 30)
    start_1 = day_start(day)
    completed = FocusSession.objects.filter(status=FocusStatus.COMPLETED)
    confirmed = ImportJob.objects.filter(status=ImportStatus.CONFIRMED)
    freezes = CoinTransaction.objects.filter(reason=CoinReason.STREAK_FREEZE_PURCHASE)
    return [
        {
            "key": "habits",
            "active_accounts_30d": len(_log_users(start_30, end)),
            "events_1d": HabitLog.objects.filter(
                created_at__gte=start_1, created_at__lt=end
            ).count(),
        },
        {
            "key": "focus",
            "active_accounts_30d": len(_focus_users(start_30, end)),
            "events_1d": completed.filter(ended_at__gte=start_1, ended_at__lt=end).count(),
        },
        {
            "key": "calendar",
            "active_accounts_30d": len(
                _users(
                    CalendarConnection.objects.filter(
                        status=CalendarStatus.ACTIVE, created_at__lt=end
                    )
                )
            ),
            "events_1d": CalendarConnection.objects.filter(
                created_at__gte=start_1, created_at__lt=end
            ).count(),
        },
        {
            "key": "imports",
            "active_accounts_30d": len(
                _users(confirmed.filter(updated_at__gte=start_30, updated_at__lt=end))
            ),
            "events_1d": confirmed.filter(updated_at__gte=start_1, updated_at__lt=end).count(),
        },
        {
            "key": "gamification",
            "active_accounts_30d": len(
                _users(freezes.filter(created_at__gte=start_30, created_at__lt=end))
            ),
            "events_1d": freezes.filter(created_at__gte=start_1, created_at__lt=end).count(),
        },
    ]


def activity_counts(day: date) -> dict[str, Any]:
    """Counts of `day` in the reporting timezone, ready for `ActivityDaily`."""
    start, end = day_start(day), day_start(day + timedelta(days=1))
    users = get_user_model().objects.all()
    active_30 = len(_active(day, 30))
    return {
        "registered_users": users.filter(created_at__lt=end)
        .filter(Q(deleted_at__isnull=True) | Q(deleted_at__gte=end))
        .count(),
        "new_users": users.filter(created_at__gte=start, created_at__lt=end).count(),
        "active_users_1d": len(_active(day, 1)),
        "active_users_7d": len(_active(day, 7)),
        "active_users_30d": active_30,
        "active_accounts_30d": active_30,
        "features": _features(day),
    }
