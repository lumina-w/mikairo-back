from django.conf import settings
from django.db import models

from core.models import BaseModel


class WeeklyReport(BaseModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="weekly_reports"
    )
    week_start = models.DateField()
    week_end = models.DateField()
    week_number = models.PositiveSmallIntegerField()
    payload = models.JSONField()
    generated_at = models.DateTimeField()
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-week_start"]
        constraints = [
            models.UniqueConstraint(fields=["user", "week_start"], name="uniq_weekly_report")
        ]
