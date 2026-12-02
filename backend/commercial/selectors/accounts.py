"""Account facts in the shape of the internal commercial contract (LW-STD-IPI 1.0.1).

Only allowlisted fields: never email, name, timezone, locale, consent or any
habit data (SR-28).
"""

from datetime import datetime
from typing import Any

ACTIVE = "active"
DELETED = "deleted"
SUSPENDED = "suspended"


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat().replace("+00:00", "Z")


def account_status(*, is_active: bool, deleted_at: datetime | None) -> str:
    if deleted_at is not None:
        return DELETED
    return ACTIVE if is_active else SUSPENDED


def account_snapshot(user: Any) -> dict[str, Any]:
    """The contract's `Account` object for a live user."""
    return {
        "id": str(user.pk),
        "account_type": "individual",
        "status": account_status(is_active=user.is_active, deleted_at=user.deleted_at),
        "created_at": iso(user.created_at),
        "updated_at": iso(user.updated_at),
        "deleted_at": iso(user.deleted_at),
        "erased": False,
        "country": None,
        "members_count": 1,
        "current_plan_code": "free",
        "current_subscription_status": "free",
        "acquisition": None,
        "contact": None,
        "display_name": None,
    }
