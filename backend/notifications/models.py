from django.conf import settings
from django.db import models

from core.enums import NotificationType
from core.models import BaseModel, ChangeSeqModel


class Notification(BaseModel, ChangeSeqModel):
    """In-app notification. `payload` holds ids and codes only; the client renders text."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    type = models.CharField(max_length=24, choices=NotificationType.choices)
    payload = models.JSONField(default=dict)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at", "created_at"])]
