"""Hooks other apps register, so `accounts` and `core` never import them.

- Exporters add one section per app to the data export.
- Deletion hooks run right after DELETE /me; purgers before the purge.
- Cleaners run in the daily cleanup task.
"""

from collections.abc import Callable
from typing import Any

Exporter = Callable[[Any], list[dict[str, Any]]]

_exporters: dict[str, Exporter] = {}
_purgers: list[Callable[[Any], None]] = []
_deletion_hooks: list[Callable[[Any], None]] = []
_cleaners: list[Callable[[], int]] = []


def register_exporter(section: str, func: Exporter) -> None:
    _exporters[section] = func


def exporters() -> dict[str, Exporter]:
    return dict(_exporters)


def register_purger(func: Callable[[Any], None]) -> None:
    if func not in _purgers:
        _purgers.append(func)


def purgers() -> list[Callable[[Any], None]]:
    return list(_purgers)


def register_deletion_hook(func: Callable[[Any], None]) -> None:
    """Runs right after DELETE /me (revoke integration tokens at once)."""
    if func not in _deletion_hooks:
        _deletion_hooks.append(func)


def deletion_hooks() -> list[Callable[[Any], None]]:
    return list(_deletion_hooks)


# Calendar link validation, provided by `integrations` (module 5). Until it is
# registered, linking a habit to a calendar answers calendar_connection_required.
_calendar_link_validator: Callable[[Any, Any], None] | None = None


def register_calendar_link_validator(func: Callable[[Any, Any], None]) -> None:
    global _calendar_link_validator
    _calendar_link_validator = func


def calendar_link_validator() -> Callable[[Any, Any], None] | None:
    return _calendar_link_validator


# Daily values of session-tracked habits, provided by `focus` (module 6):
# func(habit, start, end) -> {date: Decimal in the habit unit}.
_session_value_provider: Callable[[Any, Any, Any], dict] | None = None


def register_session_value_provider(func: Callable[[Any, Any, Any], dict]) -> None:
    global _session_value_provider
    _session_value_provider = func


def session_value_provider() -> Callable[[Any, Any, Any], dict] | None:
    return _session_value_provider


def register_cleaner(func: Callable[[], int]) -> None:
    if func not in _cleaners:
        _cleaners.append(func)


def cleaners() -> list[Callable[[], int]]:
    return list(_cleaners)
