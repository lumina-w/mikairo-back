import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from core.models import BaseModel, ChangeSeqModel


class FocusStatus(models.TextChoices):
    IN_PROGRESS = "in_progress", "in_progress"
    COMPLETED = "completed", "completed"
    INTERRUPTED = "interrupted", "interrupted"


class FocusSource(models.TextChoices):
    TIMER = "timer", "timer"
    MANUAL = "manual", "manual"


class FocusPreset(BaseModel, ChangeSeqModel):
    """`user = None` marks the two read-only defaults (25/5 and 50/10)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="focus_presets",
    )
    name = models.CharField(max_length=40)
    work_minutes = models.PositiveSmallIntegerField()
    break_minutes = models.PositiveSmallIntegerField()
    long_break_minutes = models.PositiveSmallIntegerField(null=True, blank=True)
    cycles = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def is_default(self) -> bool:
        return self.user_id is None

    def config(self) -> dict:
        return {
            "work_minutes": self.work_minutes,
            "break_minutes": self.break_minutes,
            "long_break_minutes": self.long_break_minutes,
            "cycles": self.cycles,
        }


class FocusSessionQuerySet(models.QuerySet["FocusSession"]):
    def live(self) -> "FocusSessionQuerySet":
        return self.filter(is_deleted=False)


class FocusSession(ChangeSeqModel):
    """A focus block on a linked habit (R15, R16). `id`, `updated_at` from the device."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    habit = models.ForeignKey(
        "habits.Habit", on_delete=models.CASCADE, related_name="focus_sessions"
    )
    event_instance = models.ForeignKey(
        "integrations.CalendarEventInstance",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    preset = models.ForeignKey(
        FocusPreset, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    config = models.JSONField()
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    focused_seconds = models.PositiveIntegerField(default=0)
    cycles_completed = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=12, choices=FocusStatus.choices)
    source = models.CharField(max_length=6, choices=FocusSource.choices)
    note = models.CharField(max_length=280, null=True, blank=True)
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField()

    objects = FocusSessionQuerySet.as_manager()

    class Meta:
        indexes = [models.Index(fields=["user", "started_at"])]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(status="in_progress", is_deleted=False),
                name="uniq_running_session_per_user",
            ),
        ]
