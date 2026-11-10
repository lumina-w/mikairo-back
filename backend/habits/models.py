from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models

from core.enums import Frequency, HabitKind, LinkType, Unit
from core.models import BaseModel, ChangeSeqModel

TIME_UNITS = (Unit.MINUTES, Unit.HOURS)


class HabitStatus(models.TextChoices):
    ACTIVE = "active", "active"
    ARCHIVED = "archived", "archived"


class ArchivedReason(models.TextChoices):
    AUTO_CONSOLIDATED = "auto_consolidated", "auto_consolidated"
    MANUAL = "manual", "manual"


class HabitQuerySet(models.QuerySet["Habit"]):
    def live(self) -> "HabitQuerySet":
        return self.filter(deleted_at__isnull=True)


RULE_FIELDS = (
    "unit",
    "minimum",
    "target",
    "frequency",
    "schedule_days",
    "times_per_period",
    "checkins_per_day",
)


class RuleFieldsMixin(models.Model):
    unit = models.CharField(max_length=12, choices=Unit.choices)
    minimum = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    target = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    frequency = models.CharField(max_length=8, choices=Frequency.choices)
    schedule_days = ArrayField(models.PositiveSmallIntegerField(), null=True, blank=True)
    times_per_period = models.PositiveSmallIntegerField(null=True, blank=True)
    checkins_per_day = models.PositiveSmallIntegerField(default=1)

    class Meta:
        abstract = True

    def rule_values(self) -> dict:
        return {name: getattr(self, name) for name in RULE_FIELDS}


class Habit(BaseModel, ChangeSeqModel, RuleFieldsMixin):
    """A habit; its rule fields are the ones governing the current period (R6)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="habits"
    )
    category = models.ForeignKey(
        "categories.Category",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="habits",
    )
    kind = models.CharField(max_length=8, choices=HabitKind.choices)
    title = models.CharField(max_length=60)
    description = models.CharField(max_length=500, null=True, blank=True)
    link_type = models.CharField(max_length=8, choices=LinkType.choices, default=LinkType.FREE)
    # FK to integrations.CalendarEventSeries once that app exists (module 5).
    calendar_series_id = models.UUIDField(null=True, blank=True)
    calendar_link_broken = models.BooleanField(default=False)
    status = models.CharField(max_length=8, choices=HabitStatus.choices, default=HabitStatus.ACTIVE)
    archived_at = models.DateTimeField(null=True, blank=True)
    archived_reason = models.CharField(
        max_length=20, choices=ArchivedReason.choices, null=True, blank=True
    )
    # R8: only has an effect while archived; false pauses the evaluation.
    keep_logging = models.BooleanField(default=True)
    # Presentation only, never versioned (R6).
    checkin_labels = ArrayField(models.CharField(max_length=24), null=True, blank=True)
    quick_adds = ArrayField(
        models.DecimalField(max_digits=10, decimal_places=2), null=True, blank=True
    )
    current_streak = models.PositiveIntegerField(default=0)
    best_streak = models.PositiveIntegerField(default=0)
    consecutive_met_periods = models.PositiveIntegerField(default=0)
    consolidation_from = models.DateField(null=True, blank=True)
    start_date = models.DateField()
    config_effective_from = models.DateField()
    sort_order = models.IntegerField(default=0)
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = HabitQuerySet.as_manager()

    class Meta:
        ordering = ["sort_order", "created_at"]
        indexes = [models.Index(fields=["user", "status"])]

    def __str__(self) -> str:
        return self.title

    @property
    def logging_off(self) -> bool:
        """R8: archived with `keep_logging = false`, so not evaluated and closed to new logs."""
        return self.status == HabitStatus.ARCHIVED and not self.keep_logging

    @property
    def is_session_tracked(self) -> bool:
        """Calendar-linked time habits get their value from sessions (R16)."""
        return self.link_type == LinkType.CALENDAR and self.unit in TIME_UNITS


class HabitConfigVersion(BaseModel, RuleFieldsMixin):
    """Rule fields in force from `effective_from` (R6)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    habit = models.ForeignKey(Habit, on_delete=models.CASCADE, related_name="config_versions")
    effective_from = models.DateField()

    class Meta:
        ordering = ["effective_from"]
        constraints = [
            models.UniqueConstraint(
                fields=["habit", "effective_from"], name="uniq_habit_config_from"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.habit_id} from {self.effective_from}"


class HabitPause(BaseModel):
    """Local days an archived habit with `keep_logging = false` is not evaluated (R8).

    The range starts on `starts_on` (the local day logging was turned off or
    the habit was archived with it off) and ends before `ends_on` (the local
    day it was turned back on or the habit was unarchived); `ends_on` is null
    while the pause lasts. Internal bookkeeping: not exposed by the API, not
    pulled by sync (docs/architecture.md, "Paused habits").
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    habit = models.ForeignKey(Habit, on_delete=models.CASCADE, related_name="pauses")
    starts_on = models.DateField()
    ends_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["starts_on"]
        constraints = [
            models.UniqueConstraint(
                fields=["habit"],
                condition=models.Q(ends_on__isnull=True),
                name="uniq_open_habit_pause",
            ),
            models.CheckConstraint(
                condition=models.Q(ends_on__isnull=True)
                | models.Q(ends_on__gt=models.F("starts_on")),
                name="habit_pause_not_empty",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.habit_id} {self.starts_on} to {self.ends_on or 'now'}"


class Reminder(BaseModel, ChangeSeqModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    habit = models.ForeignKey(Habit, on_delete=models.CASCADE, related_name="reminders")
    local_time = models.TimeField()
    days = ArrayField(models.PositiveSmallIntegerField(), null=True, blank=True)
    enabled = models.BooleanField(default=True)

    class Meta:
        ordering = ["local_time", "created_at"]
