import uuid
from typing import Any

from django.conf import settings
from django.db import connection, models, transaction


class BaseModel(models.Model):
    """UUID primary key and UTC timestamps for every model."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


CHANGE_SEQ_NAME = "kairo_change_seq"  # also literal in committed_change_seq()


class NextChangeSeq(models.Func):
    """`nextval` of the sync sequence, for bulk `update()` calls."""

    function = "nextval"
    template = f"%(function)s('{CHANGE_SEQ_NAME}')"
    output_field = models.BigIntegerField()

    def __init__(self) -> None:
        super().__init__()


# Key of the transaction-level advisory lock that serializes every writer of
# pulled rows (ADR 0013): any int64, fixed for the database.
CHANGE_SEQ_LOCK_KEY = 727_001


def lock_change_seq() -> None:
    """Take the change_seq writer lock until the current transaction ends (ADR 0013).

    Call it first in a transaction that locks rows (`select_for_update`) and
    then writes pulled rows, so two writers never wait on each other in
    opposite orders. Taking it again in the same transaction is free.
    """
    if not connection.in_atomic_block:
        raise RuntimeError("lock_change_seq() needs a transaction (transaction.atomic)")
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [CHANGE_SEQ_LOCK_KEY])


def next_change_seq() -> int:
    """The next change_seq, under the writer lock: values commit in the order
    they are handed out, so a pull never skips one (ADR 0013)."""
    with transaction.atomic():
        lock_change_seq()
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT nextval('{CHANGE_SEQ_NAME}')")
            return int(cursor.fetchone()[0])


def committed_change_seq() -> int:
    """Watermark for readers: every change_seq up to it is committed.

    Holding the writer lock for an instant means no writer is between its
    first value and its commit, so the sequence's last value is committed.
    """
    with transaction.atomic():
        lock_change_seq()
        with connection.cursor() as cursor:
            cursor.execute("SELECT last_value, is_called FROM kairo_change_seq")
            last_value, is_called = cursor.fetchone()
    return int(last_value) if is_called else 0


def update_with_change_seq(queryset: Any, **fields: Any) -> int:
    """Bulk `update()` of pulled rows: each row gets a new change_seq, under the
    writer lock (ADR 0013)."""
    with transaction.atomic():
        lock_change_seq()
        return int(queryset.update(change_seq=NextChangeSeq(), **fields))


class ChangeSeqModel(models.Model):
    """Rows pulled by GET /sync/pull: every write takes the next `change_seq`.

    `save()` sets it inside a transaction that holds the writer lock until it
    commits; bulk updates go through `update_with_change_seq()`.
    """

    change_seq = models.BigIntegerField(default=0, db_index=True, editable=False)

    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        with transaction.atomic():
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
    ACCOUNT_RESTORE = "account_restore", "account_restore"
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
