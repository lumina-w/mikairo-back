from datetime import datetime, timedelta
from typing import Any

from django.db.models import QuerySet
from django.utils import timezone

from core.periods import week_start
from core.time import local_midnight, local_today
from integrations.models import (
    CalendarConnection,
    CalendarEventInstance,
    CalendarEventSeries,
    EventStatus,
)


def integration_status(user: Any) -> dict[str, Any]:
    connection = CalendarConnection.objects.filter(user=user).first()
    if connection is None:
        return {"connected": False, "connection": None}
    return {
        "connected": connection.status == "active",
        "connection": {
            "id": connection.id,
            "provider": connection.provider,
            "account_email": connection.account_email,
            "status": connection.status,
            "scopes": connection.scopes,
            "last_synced_at": connection.last_synced_at,
            "last_error": connection.last_error or None,
            "included_sources": connection.sources.filter(included=True).count(),
            "created_at": connection.created_at,
            "updated_at": connection.updated_at,
        },
    }


def series_for(
    user: Any, search: str | None = None, source: Any = None
) -> QuerySet[CalendarEventSeries]:
    qs = CalendarEventSeries.objects.filter(
        user=user, is_active=True, source__included=True
    ).select_related("source")
    if search:
        qs = qs.filter(title__icontains=search)
    if source:
        qs = qs.filter(source_id=source)
    return qs.order_by("title", "id")


def instances_between(
    user: Any, start: datetime, end: datetime, series: Any = None
) -> QuerySet[CalendarEventInstance]:
    qs = (
        CalendarEventInstance.objects.filter(
            user=user, start_at__lt=end, end_at__gt=start, series__source__included=True
        )
        .exclude(status=EventStatus.CANCELLED)
        .select_related("series")
    )
    if series:
        qs = qs.filter(series_id=series)
    return qs.order_by("start_at", "id")


def block_in_progress(user: Any, series_id: Any, at: datetime) -> CalendarEventInstance | None:
    """R16: the included, non-cancelled, timed instance of the series running at `at`."""
    if series_id is None:
        return None
    return (
        CalendarEventInstance.objects.filter(
            user=user,
            series_id=series_id,
            start_at__lte=at,
            end_at__gt=at,
            is_all_day=False,
            series__source__included=True,
        )
        .exclude(status=EventStatus.CANCELLED)
        .order_by("start_at")
        .first()
    )


def events_this_week(source: Any, now: datetime | None = None) -> int:
    """Cached, non-cancelled instances of the source's active series that overlap
    the user's current week (R12, user timezone); 0 when the source is not included."""
    if not source.included:
        return 0
    user = source.user
    first = week_start(local_today(user, now or timezone.now()), user.week_start_day)
    begin = local_midnight(user, first)
    end = local_midnight(user, first + timedelta(days=7))
    return (
        CalendarEventInstance.objects.filter(
            user=user,
            series__source=source,
            series__is_active=True,
            start_at__lt=end,
            end_at__gt=begin,
        )
        .exclude(status=EventStatus.CANCELLED)
        .count()
    )
