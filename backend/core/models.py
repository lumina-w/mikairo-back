import uuid

from django.conf import settings
from django.db import models


class BaseModel(models.Model):
    """UUID primary key and UTC timestamps for every model."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AuditAction(models.TextChoices):
    LOGIN = "login", "login"
    FAILED_LOGIN = "failed_login", "failed_login"
    LOGOUT = "logout", "logout"
    PASSWORD_CHANGE = "password_change", "password_change"
    PASSWORD_RESET = "password_reset", "password_reset"
    CALENDAR_CONNECT = "calendar_connect", "calendar_connect"
    CALENDAR_DISCONNECT = "calendar_disconnect", "calendar_disconnect"
    DATA_EXPORT = "data_export", "data_export"
    ACCOUNT_DELETE = "account_delete", "account_delete"
    IMPORT_CONFIRM = "import_confirm", "import_confirm"


class AuditLog(models.Model):
    """Security-relevant event (SR-13). Never stores request content."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    user_ref = models.CharField(max_length=64, blank=True, db_index=True)
    action = models.CharField(max_length=32, choices=AuditAction.choices)
    ip_hash = models.CharField(max_length=64, blank=True)
    user_agent_hash = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.action} {self.created_at:%Y-%m-%d %H:%M}"


class IdempotencyRecord(models.Model):
    """Stored response of an operation called with an Idempotency-Key."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    scope = models.CharField(max_length=64)
    key = models.CharField(max_length=64)
    request_hash = models.CharField(max_length=64)
    response_status = models.PositiveSmallIntegerField()
    response_body = models.JSONField(null=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "scope", "key"], name="uniq_idempotency_key"),
        ]

    def __str__(self) -> str:
        return f"{self.scope} {self.created_at:%Y-%m-%d %H:%M}"
