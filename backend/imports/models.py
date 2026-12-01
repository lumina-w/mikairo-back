from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models

from core.models import BaseModel


class ImportStatus(models.TextChoices):
    UPLOADED = "uploaded", "uploaded"
    VALIDATED = "validated", "validated"
    FAILED = "failed", "failed"
    CONFIRMED = "confirmed", "confirmed"


class ImportJob(BaseModel):
    """A CSV habit import (R20). The file itself is never stored."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="import_jobs"
    )
    status = models.CharField(
        max_length=10, choices=ImportStatus.choices, default=ImportStatus.UPLOADED
    )
    file_sha256 = models.CharField(max_length=64)
    total_rows = models.PositiveIntegerField(default=0)
    valid_rows = models.PositiveIntegerField(default=0)
    errors = models.JSONField(default=list)
    preview = models.JSONField(default=list)
    rows = models.JSONField(null=True, blank=True)
    created_ids = ArrayField(models.UUIDField(), default=list, blank=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["expires_at"])]

    def __str__(self) -> str:
        return f"ImportJob {self.id} ({self.status})"
