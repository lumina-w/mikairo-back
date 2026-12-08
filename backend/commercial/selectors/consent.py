"""Which accounts the internal API may serve one by one.

An account leaves Mikairo at account level only if its user accepted a
privacy policy version that names the internal analytics purpose
(`INTERNAL_COMMERCIAL_CONSENT_POLICY_VERSION`) or a later one. Daily activity
counts are aggregates and are not filtered.
"""

from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import QuerySet

from commercial.models import CommercialTombstone


def consenting_versions() -> list[str]:
    """Policy versions that cover the purpose, up to the current one.

    Sign-up always records the current version and versions only grow, so
    this range is exact. A non-numeric current version covers nothing.
    """
    first = settings.INTERNAL_COMMERCIAL_CONSENT_POLICY_VERSION
    try:
        current = int(settings.PRIVACY_POLICY_VERSION)
    except ValueError:
        return []
    return [str(v) for v in range(first, current + 1)]


def has_consented(user: Any) -> bool:
    return str(getattr(user, "privacy_policy_version", "")) in consenting_versions()


def consenting_users() -> QuerySet[Any]:
    return get_user_model().objects.filter(privacy_policy_version__in=consenting_versions())


def shared_tombstones() -> QuerySet[CommercialTombstone]:
    return CommercialTombstone.objects.filter(consented=True)
