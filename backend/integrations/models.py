from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models

from core.models import BaseModel


class CalendarProvider(models.TextChoices):
    GOOGLE = "google", "google"


class CalendarStatus(models.TextChoices):
    ACTIVE = "active", "active"
    REVOKED = "revoked", "revoked"
    ERROR = "error", "error"


class EventStatus(models.TextChoices):
    CONFIRMED = "confirmed", "confirmed"
    TENTATIVE = "tentative", "tentative"
    CANCELLED = "cancelled", "cancelled"


class CalendarConnection(BaseModel):
    """Read-only calendar authorization. Tokens are MultiFernet ciphertext (SR-11)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="calendar_connections"
    )
    provider = models.CharField(
        max_length=10, choices=CalendarProvider.choices, default=CalendarProvider.GOOGLE
    )
    account_email = models.EmailField(blank=True)
    access_token = models.TextField()
    refresh_token = models.TextField(blank=True)
    token_expires_at = models.DateTimeField(null=True, blank=True)
    scopes = ArrayField(models.CharField(max_length=200), default=list)
    status = models.CharField(
        max_length=8, choices=CalendarStatus.choices, default=CalendarStatus.ACTIVE
    )
    last_synced_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=40, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "provider"], name="uniq_connection_per_provider"
            )
        ]

    def __str__(self) -> str:
        return f"{self.provider} {self.status}"


class CalendarSource(BaseModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    connection = models.ForeignKey(
        CalendarConnection, on_delete=models.CASCADE, related_name="sources"
    )
    external_id = models.CharField(max_length=300)
    name = models.CharField(max_length=300)
    color = models.CharField(max_length=20, blank=True)
    is_primary = models.BooleanField(default=False)
    included = models.BooleanField(default=False)
    sync_token = models.TextField(blank=True)

    class Meta:
        ordering = ["-is_primary", "name"]
        constraints = [
            models.UniqueConstraint(fields=["connection", "external_id"], name="uniq_source")
        ]

    def __str__(self) -> str:
        return self.external_id


class CalendarEventSeries(BaseModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    source = models.ForeignKey(CalendarSource, on_delete=models.CASCADE, related_name="series")
    external_id = models.CharField(max_length=300)
    title = models.CharField(max_length=500, blank=True)
    recurrence = models.TextField(null=True, blank=True)
    is_recurring = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["title"]
        constraints = [
            models.UniqueConstraint(fields=["source", "external_id"], name="uniq_series")
        ]

    def __str__(self) -> str:
        return self.external_id


class CalendarEventInstance(BaseModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    series = models.ForeignKey(
        CalendarEventSeries, on_delete=models.CASCADE, related_name="instances"
    )
    external_id = models.CharField(max_length=300)
    title = models.CharField(max_length=500, blank=True)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    is_all_day = models.BooleanField(default=False)
    status = models.CharField(
        max_length=10, choices=EventStatus.choices, default=EventStatus.CONFIRMED
    )

    class Meta:
        ordering = ["start_at"]
        indexes = [models.Index(fields=["user", "start_at"])]
        constraints = [
            models.UniqueConstraint(fields=["series", "external_id"], name="uniq_instance")
        ]

    def __str__(self) -> str:
        return self.external_id
