"""Habit to calendar series links (R14)."""

from typing import Any

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.errors import ApiError, ErrorCode
from core.models import update_with_change_seq
from integrations.models import CalendarConnection, CalendarEventSeries, CalendarStatus
from integrations.signals import calendar_link_broken


def active_connection(user: Any) -> CalendarConnection | None:
    return CalendarConnection.objects.filter(user=user, status=CalendarStatus.ACTIVE).first()


def validate_calendar_link(user: Any, series_id: Any) -> None:
    """Registered in core.registry: called when a habit is linked."""
    if active_connection(user) is None:
        raise ApiError(422, ErrorCode.CALENDAR_CONNECTION_REQUIRED, _("Connect a calendar first."))
    exists = (
        series_id is not None
        and CalendarEventSeries.objects.filter(
            user=user, id=series_id, is_active=True, source__included=True
        ).exists()
    )
    if not exists:
        raise ApiError(422, ErrorCode.CALENDAR_SERIES_INVALID, _("Choose a calendar series."))


def break_links(user: Any, series_ids: list[Any]) -> int:
    """R14: flag linked habits, keep everything else, notify."""
    from habits.models import Habit

    habits = list(
        Habit.objects.live().filter(
            user=user, calendar_series_id__in=series_ids, calendar_link_broken=False
        )
    )
    if not habits:
        return 0
    update_with_change_seq(
        Habit.objects.filter(id__in=[h.id for h in habits]),
        calendar_link_broken=True,
        updated_at=timezone.now(),
    )
    for habit in habits:
        calendar_link_broken.send(Habit, habit=habit)
    return len(habits)


def restore_links(user: Any, series_ids: list[Any]) -> int:
    from habits.models import Habit

    return update_with_change_seq(
        Habit.objects.live().filter(
            user=user, calendar_series_id__in=series_ids, calendar_link_broken=True
        ),
        calendar_link_broken=False,
        updated_at=timezone.now(),
    )


def linked_habit_ids(series_ids: list[Any]) -> dict[Any, list[Any]]:
    from habits.models import Habit

    out: dict[Any, list[Any]] = {}
    for habit_id, series_id in (
        Habit.objects.live()
        .filter(calendar_series_id__in=series_ids)
        .values_list("id", "calendar_series_id")
    ):
        out.setdefault(series_id, []).append(habit_id)
    return out
