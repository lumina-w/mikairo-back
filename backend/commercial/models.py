"""Facts the internal commercial API serves to Lúmina OS (mikairo-docs ADR 0015).

No model here has a foreign key to `User`: the rows must outlive the purge,
and they never hold personal or habit data.
"""

import uuid

from django.db import models


class CommercialEventType(models.TextChoices):
    ACCOUNT_CREATED = "account.created", "account.created"
    ACCOUNT_UPDATED = "account.updated", "account.updated"
    ACCOUNT_DELETED = "account.deleted", "account.deleted"
    ACCOUNT_ERASED = "account.erased", "account.erased"


class CommercialEvent(models.Model):
    """Append-only outbox. `sequence` is gap-free in commit order (IPI-DATA-04a)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sequence = models.BigIntegerField(unique=True, editable=False)
    type = models.CharField(max_length=32, choices=CommercialEventType.choices)
    account_id = models.UUIDField(db_index=True)
    occurred_at = models.DateTimeField()
    data = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["sequence"]

    def __str__(self) -> str:
        return f"{self.sequence} {self.type}"


class CommercialTombstone(models.Model):
    """What remains of a purged account: its random id and the erasure time."""

    account_id = models.UUIDField(primary_key=True)
    account_created_at = models.DateTimeField(null=True, blank=True)
    erased_at = models.DateTimeField(db_index=True)
    # Whether the account had accepted the internal analytics purpose; the API
    # serves only the tombstones of accounts it was allowed to serve alive.
    consented = models.BooleanField(default=False)

    def __str__(self) -> str:
        return str(self.account_id)


class ActivityDaily(models.Model):
    """Counts of one day cut at the reporting timezone. No user id is stored."""

    date = models.DateField(primary_key=True)
    registered_users = models.PositiveIntegerField()
    new_users = models.PositiveIntegerField()
    active_users_1d = models.PositiveIntegerField()
    active_users_7d = models.PositiveIntegerField()
    active_users_30d = models.PositiveIntegerField()
    active_accounts_30d = models.PositiveIntegerField()
    features = models.JSONField(default=list)
    computed_at = models.DateTimeField()

    class Meta:
        ordering = ["date"]

    def __str__(self) -> str:
        return self.date.isoformat()


class InternalAccessLog(models.Model):
    """One row per request to the internal API (SR-30). Never stores a token."""

    kid = models.CharField(max_length=64, blank=True)
    jti_hash = models.CharField(max_length=64, blank=True)
    scope = models.CharField(max_length=64, blank=True)
    path = models.CharField(max_length=200)
    status = models.PositiveSmallIntegerField()
    record_count = models.PositiveIntegerField(default=0)
    latency_ms = models.PositiveIntegerField(default=0)
    # `X-Request-ID` of Lúmina OS, or generated here; echoed in every problem (IPI-OBS-05).
    request_id = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M:%S} {self.path} {self.status}"
