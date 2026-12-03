from datetime import timedelta

import pytest
from django.db import connection, transaction
from django.utils import timezone

from accounts.services.deletion import purge_due_accounts
from accounts.tests.factories import UserFactory
from commercial.models import CommercialEvent, CommercialTombstone
from commercial.services.outbox import OUTBOX_LOCK_KEY, committed_watermark, record_event
from core.models import CHANGE_SEQ_LOCK_KEY

pytestmark = pytest.mark.django_db

ACCOUNT_KEYS = {
    "id",
    "account_type",
    "status",
    "created_at",
    "updated_at",
    "deleted_at",
    "erased",
    "country",
    "members_count",
    "current_plan_code",
    "current_subscription_status",
    "acquisition",
    "contact",
    "display_name",
}


def events_for(user):
    return list(CommercialEvent.objects.filter(account_id=user.pk).order_by("sequence"))


def request_deletion(user):
    now = timezone.now()
    user.deleted_at = now
    user.purge_after = now + timedelta(days=7)
    user.is_active = False
    user.save(update_fields=["deleted_at", "purge_after", "is_active", "updated_at"])


def test_registration_writes_account_created_without_personal_data():
    user = UserFactory()
    [event] = events_for(user)
    assert event.type == "account.created"
    assert set(event.data) == ACCOUNT_KEYS
    assert event.data["id"] == str(user.pk)
    assert event.data["status"] == "active"
    assert event.data["current_subscription_status"] == "free"
    serialized = str(event.data)
    assert user.email not in serialized
    assert user.display_name not in serialized


def test_deletion_request_writes_account_deleted():
    user = UserFactory()
    request_deletion(user)
    types = [e.type for e in events_for(user)]
    assert types == ["account.created", "account.deleted"]
    assert events_for(user)[-1].data["status"] == "deleted"


def test_cancelled_deletion_writes_account_updated_with_previous_status():
    user = UserFactory()
    request_deletion(user)
    user.is_active = True
    user.deleted_at = None
    user.purge_after = None
    user.save(update_fields=["is_active", "deleted_at", "purge_after", "updated_at"])
    last = events_for(user)[-1]
    assert last.type == "account.updated"
    assert last.data["status"] == "active"
    assert last.data["previous"] == {"status": "deleted"}


def test_staff_deactivation_writes_suspended():
    user = UserFactory()
    user.is_active = False
    user.save()
    last = events_for(user)[-1]
    assert (last.type, last.data["status"], last.data["previous"]) == (
        "account.updated",
        "suspended",
        {"status": "active"},
    )


def test_saves_that_do_not_change_status_emit_nothing():
    user = UserFactory()
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    user.display_name = "Other"
    user.save()
    assert [e.type for e in events_for(user)] == ["account.created"]


def test_purge_writes_erased_event_and_tombstone_and_nothing_personal():
    user = UserFactory()
    user_id = user.pk
    request_deletion(user)
    user.purge_after = timezone.now() - timedelta(seconds=1)
    user.save(update_fields=["purge_after"])
    assert purge_due_accounts() == 1
    erased = CommercialEvent.objects.filter(account_id=user_id).order_by("sequence").last()
    assert erased.type == "account.erased"
    assert erased.data == {}
    assert CommercialTombstone.objects.filter(account_id=user_id).exists()


def test_rolled_back_change_leaves_no_event():
    with pytest.raises(RuntimeError), transaction.atomic():
        UserFactory()
        raise RuntimeError
    assert not CommercialEvent.objects.exists()


def test_sequence_increases_and_watermark_covers_committed_events():
    first = UserFactory()
    second = UserFactory()
    a, b = events_for(first)[0], events_for(second)[0]
    assert b.sequence > a.sequence
    assert committed_watermark() == b.sequence


def test_record_event_needs_no_open_transaction():
    user = UserFactory()
    event = record_event("account.updated", user.pk, {"status": "active"})
    assert event.sequence == committed_watermark()


def test_outbox_lock_is_not_the_sync_lock():
    assert OUTBOX_LOCK_KEY != CHANGE_SEQ_LOCK_KEY


def test_synthetic_backfill_emits_one_event_per_existing_account():
    from importlib import import_module

    from django.apps import apps

    live = UserFactory()
    pending = UserFactory()
    request_deletion(pending)
    CommercialEvent.objects.all().delete()
    migration = import_module("commercial.migrations.0002_synthetic_account_events")
    with transaction.atomic(), connection.schema_editor() as editor:
        migration.emit_synthetic_events(apps, editor)
    by_account = {e.account_id: e for e in CommercialEvent.objects.all()}
    assert set(by_account) == {live.pk, pending.pk}
    assert all(e.type == "account.created" and e.data["synthetic"] for e in by_account.values())
    assert by_account[pending.pk].data["status"] == "deleted"
    assert set(by_account[live.pk].data) == ACCOUNT_KEYS | {"synthetic"}


@pytest.mark.django_db(transaction=True)
def test_outbox_lock_refuses_to_run_outside_a_transaction():
    from commercial.services.outbox import lock_outbox

    with pytest.raises(RuntimeError):
        lock_outbox()


@pytest.mark.django_db(transaction=True)
def test_watermark_waits_for_a_concurrent_writer_and_sequences_commit_in_order():
    """IPI-TEST-08 / IPI-DATA-04a: no reader sees past an event that can still commit."""
    import threading
    import uuid

    from django.db import OperationalError, connections

    holding = threading.Event()
    release = threading.Event()
    sequences: dict[str, int] = {}

    def writer(name: str, hold: bool) -> None:
        try:
            with transaction.atomic():
                sequences[name] = record_event("account.updated", uuid.uuid4(), {}).sequence
                if hold:
                    holding.set()
                    release.wait(10)
        finally:
            connections.close_all()

    first = threading.Thread(target=writer, args=("first", True))
    first.start()
    assert holding.wait(10)
    second = threading.Thread(target=writer, args=("second", False))
    second.start()
    try:
        with pytest.raises(OperationalError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL lock_timeout = '300ms'")
            committed_watermark()
        assert "second" not in sequences
    finally:
        release.set()
        first.join(10)
        second.join(10)
    assert sequences["second"] == sequences["first"] + 1
    assert committed_watermark() == sequences["second"]
    assert list(CommercialEvent.objects.values_list("sequence", flat=True)) == [
        sequences["first"],
        sequences["second"],
    ]
