import uuid
from typing import Any

from django.conf import settings
from django.db import connection, models


class BaseModel(models.Model):
    """UUID primary key and UTC timestamps for every model."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


CHANGE_SEQ_NAME = "kairo_change_seq"


class NextChangeSeq(models.Func):
    """`nextval` of the sync sequence, for bulk `update()` calls."""

    function = "nextval"
    template = f"%(function)s('{CHANGE_SEQ_NAME}')"
    output_field = models.BigIntegerField()

    def __init__(self) -> None:
        super().__init__()


def next_change_seq() -> int:
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT nextval('{CHANGE_SEQ_NAME}')")
        return int(cursor.fetchone()[0])


class ChangeSeqModel(models.Model):
    """Rows pulled by GET /sync/pull: every write takes the next `change_seq`.

    `save()` sets it; bulk updates must set `change_seq=NextChangeSeq()`.
    """

    change_seq = models.BigIntegerField(default=0, db_index=True, editable=False)

    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.change_seq = next_change_seq()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = {*update_fields, "change_seq"}
        super().save(*args, **kwargs)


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


class SyncTombstone(models.Model):
    """Hard deletes of pulled rows (`Reminder`, `FocusPreset`, `PeriodResult`), so
    `GET /sync/pull` can send `op = delete`. Purged after `TOMBSTONE_RETENTION_DAYS`."""

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    entity = models.CharField(max_length=20)
    object_id = models.UUIDField()
    change_seq = models.BigIntegerField(db_index=True)
    deleted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "change_seq"])]

    def __str__(self) -> str:
        return f"{self.entity} {self.object_id}"
