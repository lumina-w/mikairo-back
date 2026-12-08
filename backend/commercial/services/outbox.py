"""Transactional outbox of account lifecycle events (mikairo-docs ADR 0015).

Same technique as ADR 0013 with its own lock key: every writer takes the
outbox lock before it allocates a `sequence`, so values commit in the order
they are handed out, and readers stop at the committed watermark. The sync
lock is not involved, so account events never wait on sync writes.
"""

import uuid
from datetime import datetime
from typing import Any

from django.db import connection, transaction
from django.utils import timezone

from commercial.models import CommercialEvent, CommercialEventType, CommercialTombstone

SEQUENCE_NAME = "commercial_event_seq"  # also literal in committed_watermark()
OUTBOX_LOCK_KEY = 727_002  # distinct from core.models.CHANGE_SEQ_LOCK_KEY


def lock_outbox() -> None:
    if not connection.in_atomic_block:
        raise RuntimeError("lock_outbox() needs a transaction (transaction.atomic)")
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [OUTBOX_LOCK_KEY])


def record_event(
    event_type: CommercialEventType | str,
    account_id: uuid.UUID | str,
    data: dict[str, Any],
    occurred_at: datetime | None = None,
) -> CommercialEvent:
    """Append one event in the caller's transaction (a savepoint if one is open)."""
    with transaction.atomic():
        lock_outbox()
        with connection.cursor() as cursor:
            cursor.execute("SELECT nextval(%s)", [SEQUENCE_NAME])
            sequence = int(cursor.fetchone()[0])
        return CommercialEvent.objects.create(
            sequence=sequence,
            type=event_type,
            account_id=account_id,
            occurred_at=occurred_at or timezone.now(),
            data=data,
        )


def committed_watermark() -> int:
    """Every event with a `sequence` up to this value is committed."""
    with transaction.atomic():
        lock_outbox()
        with connection.cursor() as cursor:
            cursor.execute("SELECT last_value, is_called FROM commercial_event_seq")
            last_value, is_called = cursor.fetchone()
    return int(last_value) if is_called else 0


def record_erasure(
    account_id: uuid.UUID | str,
    account_created_at: datetime | None = None,
    erased_at: datetime | None = None,
    consented: bool = False,
) -> None:
    """`account.erased` plus the tombstone, in the purge transaction."""
    erased_at = erased_at or timezone.now()
    with transaction.atomic():
        record_event(CommercialEventType.ACCOUNT_ERASED, account_id, {}, erased_at)
        CommercialTombstone.objects.update_or_create(
            account_id=account_id,
            defaults={
                "erased_at": erased_at,
                "account_created_at": account_created_at,
                "consented": consented,
            },
        )
