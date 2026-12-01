"""Habit validation (R3, R4, docs/data-model/erd.md "Habit")."""

from decimal import Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from core import registry
from core.enums import Frequency, HabitKind, LinkType, Unit
from core.errors import ApiError, ErrorCode

MAX_TIMES = {Frequency.WEEKLY: 7, Frequency.MONTHLY: 31}


class Errors:
    def __init__(self) -> None:
        self.items: dict[str, list[dict[str, str]]] = {}

    def add(self, field: str, code: str, message: Any) -> None:
        self.items.setdefault(field, []).append({"code": code, "message": str(message)})

    def raise_if_any(self) -> None:
        if self.items:
            raise ApiError(
                400,
                ErrorCode.VALIDATION_ERROR,
                _("One or more fields are invalid."),
                errors=self.items,
            )


def normalize_config(kind: str, config: dict[str, Any]) -> dict[str, Any]:
    """Fill defaults: negative habits are `check`, one check-in, no minimum."""
    config = dict(config)
    config.setdefault("checkins_per_day", 1)
    if kind == HabitKind.NEGATIVE:
        config.setdefault("unit", Unit.CHECK)
        for name in ("minimum", "target", "times_per_period"):
            config.setdefault(name, None)
    for name in ("minimum", "target", "schedule_days", "times_per_period"):
        config.setdefault(name, None)
    if config.get("schedule_days"):
        config["schedule_days"] = sorted(set(config["schedule_days"]))
    for name in ("minimum", "target"):
        if config.get(name) is not None:
            config[name] = Decimal(str(config[name])).quantize(Decimal("0.01"))
    return config


def validate_presentation(kind: str, data: dict[str, Any], errors: Errors) -> None:
    """Presentation fields (not versioned, R6): quick adds only on positive habits."""
    if kind == HabitKind.NEGATIVE and data.get("quick_adds") is not None:
        errors.add(
            "quick_adds", "not_allowed_for_negative", _("Quick adds are for habits to build.")
        )


def validate_config(kind: str, config: dict[str, Any], errors: Errors) -> None:
    unit = config.get("unit")
    minimum, target = config.get("minimum"), config.get("target")
    frequency = config.get("frequency")
    checkins = config.get("checkins_per_day") or 1
    times = config.get("times_per_period")
    days = config.get("schedule_days")

    if kind == HabitKind.NEGATIVE:
        if unit != Unit.CHECK:
            errors.add("unit", "negative_requires_check", _("A habit to quit uses check-ins."))
        for name in ("minimum", "target", "times_per_period"):
            if config.get(name) is not None:
                errors.add(name, "not_allowed_for_negative", _("Not used by a habit to quit."))
        if checkins != 1:
            errors.add(
                "checkins_per_day", "not_allowed_for_negative", _("Not used by a habit to quit.")
            )
    else:
        if not unit:
            errors.add("unit", "required", _("This field is required."))
        if minimum is None:
            errors.add("minimum", "required", _("This field is required."))
        elif minimum <= 0:
            errors.add("minimum", "min_value", _("Must be greater than zero."))
        if target is not None and minimum is not None and target < minimum:
            errors.add(
                "target", "target_below_minimum", _("Must be greater than or equal to the minimum.")
            )
        if unit == Unit.CHECK and minimum is not None and minimum != minimum.to_integral_value():
            errors.add("minimum", "whole_number", _("Check-ins are counted in whole numbers."))
        if unit == Unit.CHECK and target is not None and target != target.to_integral_value():
            errors.add("target", "whole_number", _("Check-ins are counted in whole numbers."))
        if (
            unit == Unit.CHECK
            and frequency == Frequency.DAILY
            and not times
            and minimum is not None
            and minimum > checkins
        ):
            errors.add(
                "minimum", "minimum_above_checkins", _("Cannot exceed the check-ins per day.")
            )

    if checkins > 1 and unit != Unit.CHECK:
        errors.add(
            "checkins_per_day",
            "checkins_require_check_unit",
            _("Only check habits have several check-ins a day."),
        )

    if frequency == Frequency.DAILY:
        if times is not None:
            errors.add(
                "times_per_period",
                "not_allowed_for_frequency",
                _("Daily habits use schedule days."),
            )
    elif frequency in MAX_TIMES:
        if days is not None:
            errors.add(
                "schedule_days",
                "not_allowed_for_frequency",
                _("Use a daily habit with schedule days."),
            )
        if times is not None and not 1 <= times <= MAX_TIMES[frequency]:
            errors.add("times_per_period", "out_of_range", _("Out of range for this frequency."))
    if days is not None and (not days or any(d < 1 or d > 7 for d in days)):
        errors.add("schedule_days", "invalid", _("Use ISO weekdays 1 (Monday) to 7 (Sunday)."))


def validate_link(user: Any, link_type: str, series: Any, errors: Errors) -> None:
    if link_type == LinkType.FREE:
        if series is not None:
            errors.add(
                "calendar_series",
                "not_allowed_for_free",
                _("Free habits are not linked to a calendar."),
            )
        return
    errors.raise_if_any()
    validator = registry.calendar_link_validator()
    if validator is None:
        raise ApiError(422, ErrorCode.CALENDAR_CONNECTION_REQUIRED, _("Connect a calendar first."))
    validator(user, series)
