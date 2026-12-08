"""Account lifecycle events from `User` saves and deletes.

Receivers of Django model signals, so `accounts` never imports this app.
`User.save()` runs inside a transaction, so each event commits or rolls back
with the change it describes; `user.delete()` runs inside the collector's
transaction.
"""

from typing import Any

from django.utils import timezone

from commercial.models import CommercialEventType
from commercial.selectors.accounts import DELETED, account_snapshot, account_status
from commercial.selectors.consent import has_consented
from commercial.services.outbox import record_erasure, record_event

# Fields whose change can move the account status; saves that touch none of
# them (a login updating `last_login`) cost no query and emit nothing.
STATUS_FIELDS = frozenset({"is_active", "deleted_at"})
_PREVIOUS = "_commercial_previous_status"


def remember_previous_status(
    sender: Any, instance: Any, update_fields: Any = None, **_: Any
) -> None:
    if instance._state.adding:
        return
    if update_fields is not None and not STATUS_FIELDS.intersection(update_fields):
        return
    previous = sender.objects.filter(pk=instance.pk).values("is_active", "deleted_at").first()
    if previous is not None:
        setattr(instance, _PREVIOUS, account_status(**previous))


def on_user_saved(sender: Any, instance: Any, created: bool, **_: Any) -> None:
    now = timezone.now()
    if created:
        record_event(
            CommercialEventType.ACCOUNT_CREATED, instance.pk, account_snapshot(instance), now
        )
        return
    previous = instance.__dict__.pop(_PREVIOUS, None)
    if previous is None:
        return
    snapshot = account_snapshot(instance)
    current = snapshot["status"]
    if current == previous:
        return
    if current == DELETED:
        record_event(CommercialEventType.ACCOUNT_DELETED, instance.pk, snapshot, now)
    else:
        snapshot["previous"] = {"status": previous}
        record_event(CommercialEventType.ACCOUNT_UPDATED, instance.pk, snapshot, now)


def on_user_deleted(sender: Any, instance: Any, **_: Any) -> None:
    record_erasure(
        instance.pk, account_created_at=instance.created_at, consented=has_consented(instance)
    )
