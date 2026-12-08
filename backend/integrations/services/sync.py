"""Incremental calendar sync (mikairo-docs calendar-integration.md, R14)."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from integrations.models import (
    CalendarConnection,
    CalendarEventInstance,
    CalendarEventSeries,
    CalendarSource,
    CalendarStatus,
    EventStatus,
)
from integrations.providers import get_provider
from integrations.providers.google import ProviderError
from integrations.services.links import break_links, restore_links
from integrations.services.oauth import access_token
from integrations.signals import calendar_sync_error

logger = logging.getLogger(__name__)


def window(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or timezone.now()
    return (
        now - timedelta(days=settings.CALENDAR_WINDOW_PAST_DAYS),
        now + timedelta(days=settings.CALENDAR_WINDOW_FUTURE_DAYS),
    )


def _instant(value: dict[str, Any]) -> tuple[datetime | None, bool]:
    if value.get("dateTime"):
        return parse_datetime(value["dateTime"]), False
    if value.get("date"):
        day = parse_date(value["date"])
        if day is None:
            return None, True
        return datetime.combine(day, datetime.min.time(), tzinfo=UTC), True
    return None, False


def apply_events(
    source: CalendarSource, events: list[dict[str, Any]], *, full: bool, now: datetime
) -> set[Any]:
    """Upsert series and instances; returns ids of series touched."""
    touched: set[Any] = set()
    start, end = window(now)
    for event in events:
        series_external = event.get("recurringEventId") or event["id"]
        series, _created = CalendarEventSeries.objects.get_or_create(
            source=source,
            external_id=series_external,
            defaults={"user": source.user, "is_recurring": bool(event.get("recurringEventId"))},
        )
        touched.add(series.id)
        if event.get("status") == EventStatus.CANCELLED:
            CalendarEventInstance.objects.filter(series=series, external_id=event["id"]).delete()
            if not event.get("recurringEventId"):
                CalendarEventInstance.objects.filter(series=series).delete()
            continue
        starts, all_day = _instant(event.get("start", {}))
        ends, _all = _instant(event.get("end", {}))
        if starts is None or ends is None:
            continue
        title = (event.get("summary") or "")[:500]
        if title and series.title != title:
            series.title = title
        series.last_seen_at = now
        series.save(update_fields=["title", "last_seen_at", "updated_at"])
        if ends < start or starts > end:
            continue
        CalendarEventInstance.objects.update_or_create(
            series=series,
            external_id=event["id"],
            defaults={
                "user": source.user,
                "title": title,
                "start_at": starts,
                "end_at": ends,
                "is_all_day": all_day,
                "status": (
                    event.get("status")
                    if event.get("status") in EventStatus.values
                    else EventStatus.CONFIRMED
                ),
            },
        )
    CalendarEventInstance.objects.filter(series__source=source).filter(end_at__lt=start).delete()
    return touched


def refresh_series_state(source: CalendarSource) -> None:
    """A series with no live instance left in the window is gone (R14)."""
    live = set(
        CalendarEventInstance.objects.filter(series__source=source)
        .exclude(status=EventStatus.CANCELLED)
        .values_list("series_id", flat=True)
    )
    series = list(CalendarEventSeries.objects.filter(source=source))
    gone = [s.id for s in series if s.id not in live and s.is_active]
    back = [s.id for s in series if s.id in live and not s.is_active]
    if gone:
        CalendarEventSeries.objects.filter(id__in=gone).update(
            is_active=False, updated_at=timezone.now()
        )
        break_links(source.user, gone)
    if back:
        CalendarEventSeries.objects.filter(id__in=back).update(
            is_active=True, updated_at=timezone.now()
        )
        restore_links(source.user, back)


def sync_source(source: CalendarSource, token: str, now: datetime) -> None:
    provider = get_provider()
    start, end = window(now)
    result = provider.sync_events(token, source.external_id, source.sync_token, start, end)
    full = not source.sync_token
    if result.full_resync_required:
        CalendarEventSeries.objects.filter(source=source).delete()
        source.sync_token = ""  # nosec B105 - clears the sync cursor
        result = provider.sync_events(token, source.external_id, "", start, end)
        full = True
    with transaction.atomic():
        apply_events(source, result.events, full=full, now=now)
        refresh_series_state(source)
        source.sync_token = result.next_sync_token
        source.save(update_fields=["sync_token", "updated_at"])


def sync_connection(connection: CalendarConnection, now: datetime | None = None) -> bool:
    now = now or timezone.now()
    if connection.status != CalendarStatus.ACTIVE:
        return False
    try:
        token = access_token(connection)
        for source in connection.sources.filter(included=True):
            sync_source(source, token, now)
    except ProviderError as exc:
        logger.warning("calendar_sync_failed", extra={"code": exc.code})
        connection.last_error = exc.code
        if exc.code == "invalid_grant":
            connection.status = CalendarStatus.ERROR
        connection.save(update_fields=["last_error", "status", "updated_at"])
        if exc.code in ("invalid_grant",):
            calendar_sync_error.send(CalendarConnection, connection=connection, code=exc.code)
        if exc.code in ("rate_limited", "provider_error"):
            raise
        return False
    connection.last_synced_at = now
    connection.last_error = ""
    connection.save(update_fields=["last_synced_at", "last_error", "updated_at"])
    return True


@transaction.atomic
def set_source_included(source: CalendarSource, included: bool) -> CalendarSource:
    if source.included == included:
        return source
    source.included = included
    if not included:
        series_ids = list(source.series.values_list("id", flat=True))
        source.series.all().delete()
        source.sync_token = ""  # nosec B105 - clears the sync cursor
        break_links(source.user, series_ids)
    source.save(update_fields=["included", "sync_token", "updated_at"])
    if included:
        from integrations.tasks import sync_calendar_connection

        transaction.on_commit(lambda: sync_calendar_connection.delay(str(source.connection_id)))
    return source
