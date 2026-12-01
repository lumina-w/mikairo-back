import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from core.models import BaseModel, ChangeSeqModel


class NegativeStatus(models.TextChoices):
    CLEAN = "clean", "clean"
    RELAPSE = "relapse", "relapse"


class LogSource(models.TextChoices):
    MANUAL = "manual", "manual"
    QUICK = "quick", "quick"


class HabitLogQuerySet(models.QuerySet["HabitLog"]):
    def live(self) -> "HabitLogQuerySet":
        return self.filter(is_deleted=False)


class HabitLog(ChangeSeqModel):
    """One check-in (R3, R4). `id` and `updated_at` come from the device (R13)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    habit = models.ForeignKey("habits.Habit", on_delete=models.CASCADE, related_name="logs")
    local_date = models.DateField()
    value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    checkin_index = models.PositiveSmallIntegerField(null=True, blank=True)
    negative_status = models.CharField(
        max_length=8, choices=NegativeStatus.choices, null=True, blank=True
    )
    source = models.CharField(max_length=6, choices=LogSource.choices)
    note = models.CharField(max_length=280, null=True, blank=True)
    client_created_at = models.DateTimeField()
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField()

    objects = HabitLogQuerySet.as_manager()

    class Meta:
        indexes = [models.Index(fields=["user", "habit", "local_date"])]
        constraints = [
            models.UniqueConstraint(
                fields=["habit", "local_date", "checkin_index"],
                condition=Q(is_deleted=False, checkin_index__isnull=False),
                name="uniq_live_checkin_slot",
            ),
            models.UniqueConstraint(
                fields=["habit", "local_date"],
                condition=Q(is_deleted=False, negative_status__isnull=False),
                name="uniq_live_negative_day",
            ),
        ]


class PeriodResult(BaseModel, ChangeSeqModel):
    """Evaluation of a closed period (R3 to R6)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    habit = models.ForeignKey(
        "habits.Habit", on_delete=models.CASCADE, related_name="period_results"
    )
    config_version = models.ForeignKey(
        "habits.HabitConfigVersion", on_delete=models.PROTECT, related_name="+"
    )
    period_start = models.DateField()
    period_end = models.DateField()
    total_value = models.DecimalField(max_digits=12, decimal_places=2)
    qualifying_days = models.PositiveIntegerField(null=True, blank=True)
    met_minimum = models.BooleanField()
    met_target = models.BooleanField()
    protected_by_freeze = models.BooleanField(default=False)
    streak_after = models.PositiveIntegerField(default=0)
    evaluated_at = models.DateTimeField()

    class Meta:
        ordering = ["period_start"]
        constraints = [
            models.UniqueConstraint(fields=["habit", "period_start"], name="uniq_period_result"),
        ]
        indexes = [models.Index(fields=["user", "period_end"])]


class Milestone(BaseModel, ChangeSeqModel):
    """R9: once per habit, threshold and streak."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    habit = models.ForeignKey("habits.Habit", on_delete=models.CASCADE, related_name="milestones")
    threshold_days = models.PositiveSmallIntegerField()
    streak_started_on = models.DateField()
    achieved_at = models.DateTimeField()
    seen_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-achieved_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["habit", "threshold_days", "streak_started_on"],
                name="uniq_milestone_per_streak",
            ),
        ]
