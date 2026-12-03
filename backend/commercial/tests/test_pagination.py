"""Incremental sync of `/accounts` (LW-STD-IPI IPI-API-08): the (updated_at, id)
cursor never skips or repeats an account, whatever the ties and writes."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def _walk(service, limit, **params):
    """Every page of /accounts; returns the ids in order and the page count."""
    ids, pages, cursor = [], 0, None
    while True:
        query = dict(params, limit=limit)
        if cursor:
            query["cursor"] = cursor
        body = service("/accounts", **query).json()
        pages += 1
        ids += [a["id"] for a in body["data"]]
        if not body["page"]["has_more"]:
            return ids, pages
        cursor = body["page"]["next_cursor"]


def _set_updated_at(users, moment):
    get_user_model().objects.filter(pk__in=[u.pk for u in users]).update(updated_at=moment)


def test_identical_timestamps_across_page_boundaries(service):
    users = [UserFactory() for _ in range(7)]
    _set_updated_at(users, timezone.now() - timedelta(hours=1))
    for limit in (1, 2, 3, 6):
        ids, _ = _walk(service, limit)
        assert ids == sorted(str(u.pk) for u in users), limit


def test_full_walk_returns_every_account_once(service):
    users = [UserFactory() for _ in range(60)]
    base = timezone.now() - timedelta(days=1)
    # Groups of five share a timestamp, so most page boundaries fall on a tie.
    for index in range(0, 60, 5):
        _set_updated_at(users[index : index + 5], base + timedelta(seconds=index))
    ids, pages = _walk(service, 7)
    assert len(ids) == len(set(ids)) == 60
    assert set(ids) == {str(u.pk) for u in users}
    assert pages == 9


def test_updates_during_pagination_are_not_lost(service):
    users = [UserFactory() for _ in range(6)]
    base = timezone.now() - timedelta(hours=2)
    for index, user in enumerate(users):
        _set_updated_at([user], base + timedelta(seconds=index))
    first = service("/accounts", limit=3).json()
    seen = [a["id"] for a in first["data"]]
    # An account already returned changes: it moves past the cursor and comes
    # back on a later page, so the consumer sees its newest state.
    changed = users[0]
    _set_updated_at([changed], timezone.now())
    created = UserFactory()
    rest, cursor = [], first["page"]["next_cursor"]
    while cursor:
        body = service("/accounts", limit=3, cursor=cursor).json()
        rest += [a["id"] for a in body["data"]]
        cursor = body["page"]["next_cursor"] if body["page"]["has_more"] else None
    assert set(seen + rest) == {str(u.pk) for u in users} | {str(created.pk)}
    assert rest[-2:] == [str(changed.pk), str(created.pk)] or rest[-2:] == [
        str(created.pk),
        str(changed.pk),
    ]


def test_updated_since_starts_the_walk_at_the_instant(service):
    old, recent = UserFactory(), UserFactory()
    _set_updated_at([old], timezone.now() - timedelta(days=3))
    since = timezone.now() - timedelta(days=1)
    _set_updated_at([recent], since)
    ids, _ = _walk(service, 10, updated_since=since.isoformat())
    assert ids == [str(recent.pk)]


def test_query_count_does_not_grow_with_the_page(service, make_token):
    for _ in range(40):
        UserFactory()
    counts = []
    for limit in (2, 40):
        token = make_token()
        with CaptureQueriesContext(connection) as queries:
            response = service("/accounts", token=token, limit=limit)
        assert response.status_code == 200
        counts.append(len(queries))
    assert counts[0] == counts[1]
