"""Habit lifecycle: create, edit (R6), archive (R8), soft delete (R7)."""

from datetime import date, timedelta
from typing import Any

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.enums import LinkType
from core.errors import ApiError, ErrorCode
from core.periods import first_boundary_on_or_after, period_bounds
from core.time import local_today
from habits.models import (
    RULE_FIELDS,
    ArchivedReason,
    Habit,
    HabitConfigVersion,
    HabitStatus,
    Reminder,
)
from habits.services.pauses import sync_pause
from habits.services.rules import (
    Errors,
    normalize_config,
    validate_config,
    validate_link,
    validate_presentation,
)

MAX_REMINDERS = 10


def _category_of(user: Any, category_id: Any) -> Any:
    from categories.models import Category

    if category_id is None:
        return None
    category = Category.objects.live().filter(user=user, id=category_id).first()
    if category is None:
        raise ApiError(
            400,
            ErrorCode.VALIDATION_ERROR,
            _("One or more fields are invalid."),
            errors={
                "category": [{"code": "does_not_exist", "message": str(_("Unknown category."))}]
            },
        )
    return category


@transaction.atomic
def create_habit(user: Any, data: dict[str, Any]) -> Habit:
    kind = data["kind"]
    config = normalize_config(kind, {k: data[k] for k in RULE_FIELDS if k in data})
    link_type = data.get("link_type", LinkType.FREE)
    errors = Errors()
    validate_config(kind, config, errors)
    validate_presentation(kind, data, errors)
    reminders = data.get("reminders") or []
    if len(reminders) > MAX_REMINDERS:
        errors.add("reminders", "max_length", _("At most 10 reminders."))
    category = _category_of(user, data.get("category"))
    validate_link(user, link_type, data.get("calendar_series"), errors)
    errors.raise_if_any()

    today = local_today(user)
    effective_from = period_bounds(config["frequency"], today, user.week_start_day)[0]
    habit = Habit.objects.create(
        user=user,
        category=category,
        kind=kind,
        title=data["title"].strip(),
        description=data.get("description"),
        link_type=link_type,
        calendar_series_id=data.get("calendar_series"),
        sort_order=data.get("sort_order", 0),
        keep_logging=data.get("keep_logging", True),
        checkin_labels=data.get("checkin_labels"),
        quick_adds=data.get("quick_adds"),
        start_date=today,
        config_effective_from=effective_from,
        consolidation_from=None,
        **config,
    )
    HabitConfigVersion.objects.create(
        user=user, habit=habit, effective_from=effective_from, **config
    )
    for item in reminders:
        Reminder.objects.create(user=user, habit=habit, **item)
    return habit


def scheduled_version(habit: Habit, today: date | None = None) -> HabitConfigVersion | None:
    today = today or local_today(habit.user)
    return habit.config_versions.filter(effective_from__gt=today).order_by("effective_from").first()


def _effective_from(habit: Habit, new_frequency: str, today: date) -> date:
    """R6: next period; a new frequency starts on its first boundary after the current period."""
    wsd = habit.user.week_start_day
    _start, current_end = period_bounds(habit.frequency, today, wsd)
    day_after = current_end + timedelta(days=1)
    if new_frequency == habit.frequency:
        return day_after
    return first_boundary_on_or_after(new_frequency, day_after, wsd)


@transaction.atomic
def update_habit(habit: Habit, data: dict[str, Any]) -> Habit:
    user = habit.user
    today = local_today(user)
    errors = Errors()

    rule_changes = {k: data[k] for k in RULE_FIELDS if k in data}
    pending = scheduled_version(habit, today)
    if rule_changes:
        base = pending.rule_values() if pending else habit.rule_values()
        new_config = normalize_config(habit.kind, {**base, **rule_changes})
        validate_config(habit.kind, new_config, errors)
    link_type = data.get("link_type", habit.link_type)
    series = (
        data.get("calendar_series", habit.calendar_series_id)
        if link_type == LinkType.CALENDAR
        else None
    )
    if (
        "calendar_series" in data
        and link_type == LinkType.FREE
        and data["calendar_series"] is not None
    ):
        errors.add(
            "calendar_series",
            "not_allowed_for_free",
            _("Free habits are not linked to a calendar."),
        )
    if link_type == LinkType.CALENDAR and ("link_type" in data or "calendar_series" in data):
        validate_link(user, link_type, series, errors)
    if "category" in data:
        habit.category = _category_of(user, data["category"])
    validate_presentation(habit.kind, data, errors)
    errors.raise_if_any()

    for field in (
        "title",
        "description",
        "sort_order",
        "checkin_labels",
        "quick_adds",
        "keep_logging",
    ):
        if field in data:
            setattr(habit, field, data[field].strip() if field == "title" else data[field])
    if "link_type" in data or "calendar_series" in data:
        changed_series = series != habit.calendar_series_id
        habit.link_type = link_type
        habit.calendar_series_id = series
        if changed_series or link_type == LinkType.FREE:
            habit.calendar_link_broken = False
    habit.save()
    if "keep_logging" in data:
        # R8: turning logging back on resumes the evaluation from today.
        sync_pause(habit, today)

    if rule_changes and habit.start_date == today:
        # Same day as creation: the habit is still being set up, so the change
        # applies at once and replaces the first version (R6 exception).
        HabitConfigVersion.objects.filter(habit=habit).delete()
        effective_from = period_bounds(new_config["frequency"], today, user.week_start_day)[0]
        HabitConfigVersion.objects.create(
            user=user, habit=habit, effective_from=effective_from, **new_config
        )
        for name, value in new_config.items():
            setattr(habit, name, value)
        habit.config_effective_from = effective_from
        habit.save()
        from tracking.services.evaluation import evaluate_habit

        evaluate_habit(habit)
    elif rule_changes:
        HabitConfigVersion.objects.filter(habit=habit, effective_from__gt=today).delete()
        if new_config != normalize_config(habit.kind, habit.rule_values()):
            HabitConfigVersion.objects.create(
                user=user,
                habit=habit,
                effective_from=_effective_from(habit, new_config["frequency"], today),
                **new_config,
            )
    return habit


def apply_due_configs(user: Any, today: date | None = None) -> int:
    """Copy versions whose period has started onto their habits (R6)."""
    today = today or local_today(user)
    due = (
        HabitConfigVersion.objects.filter(
            user=user,
            effective_from__lte=today,
            effective_from__gt=F("habit__config_effective_from"),
        )
        .select_related("habit")
        .order_by("habit_id", "effective_from")
    )
    latest: dict[Any, HabitConfigVersion] = {}
    for version in due:
        latest[version.habit_id] = version
    for version in latest.values():
        habit = version.habit
        for name, value in version.rule_values().items():
            setattr(habit, name, value)
        habit.config_effective_from = version.effective_from
        habit.save()
    return len(latest)


@transaction.atomic
def archive_habit(habit: Habit, reason: str = ArchivedReason.MANUAL) -> Habit:
    """R8: the habit leaves Today; `keep_logging` decides whether it is still evaluated."""
    if habit.status != HabitStatus.ARCHIVED:
        habit.status = HabitStatus.ARCHIVED
        habit.archived_at = timezone.now()
        habit.archived_reason = reason
        habit.save(update_fields=["status", "archived_at", "archived_reason", "updated_at"])
        sync_pause(habit)
    return habit


@transaction.atomic
def unarchive_habit(habit: Habit) -> Habit:
    """R8: the 30 periods are counted again from today; a paused habit resumes today."""
    if habit.status == HabitStatus.ARCHIVED:
        habit.status = HabitStatus.ACTIVE
        habit.archived_at = None
        habit.archived_reason = None
        habit.consecutive_met_periods = 0
        habit.consolidation_from = local_today(habit.user)
        habit.save(
            update_fields=[
                "status",
                "archived_at",
                "archived_reason",
                "consecutive_met_periods",
                "consolidation_from",
                "updated_at",
            ]
        )
        sync_pause(habit)
    return habit


def delete_habit(habit: Habit) -> None:
    habit.deleted_at = timezone.now()
    habit.save(update_fields=["deleted_at", "updated_at"])


def create_reminder(habit: Habit, data: dict[str, Any]) -> Reminder:
    if habit.reminders.count() >= MAX_REMINDERS:
        raise ApiError(
            400,
            ErrorCode.VALIDATION_ERROR,
            _("One or more fields are invalid."),
            errors={
                "non_field_errors": [
                    {"code": "max_reminders", "message": str(_("At most 10 reminders."))}
                ]
            },
        )
    return Reminder.objects.create(user=habit.user, habit=habit, **data)


def update_reminder(reminder: Reminder, data: dict[str, Any]) -> Reminder:
    for field in ("local_time", "days", "enabled"):
        if field in data:
            setattr(reminder, field, data[field])
    reminder.save()
    return reminder
