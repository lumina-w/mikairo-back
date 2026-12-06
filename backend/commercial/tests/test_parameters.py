"""Parameter manipulation and data minimization on the internal API (OWASP API
Top 10: API3 excessive data exposure, API4 resource consumption, API8 input
handling). A bad value is always a 4xx problem, never a 500 or a full scan."""

import base64
import json

import pytest

from accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def _cursor(values) -> str:
    return base64.urlsafe_b64encode(json.dumps(values).encode()).decode().rstrip("=")


def _code(response):
    assert response["Content-Type"] == "application/problem+json", response.status_code
    return response.status_code, response.json()["code"]


@pytest.mark.parametrize(
    "cursor",
    [
        "garbage",
        _cursor(["2026-12-01T00:00:00+00:00"]),
        _cursor(["2026-12-01T00:00:00+00:00", "not-a-uuid"]),
        _cursor(["2026-02-30T00:00:00+00:00", "00000000-0000-0000-0000-000000000000"]),
        _cursor(["2026-12-01T00:00:00", "00000000-0000-0000-0000-000000000000"]),
        _cursor(["yesterday", "00000000-0000-0000-0000-000000000000"]),
        _cursor([1, 2]),
        _cursor({"at": "x"}),
        "",
    ],
)
def test_invalid_account_cursors_are_refused(service, cursor):
    UserFactory()
    response = service("/accounts", cursor=cursor)
    if cursor == "":
        assert response.status_code == 200
    else:
        assert _code(response) == (400, "invalid_cursor")


@pytest.mark.parametrize(
    "params",
    [
        {"limit": "0"},
        {"limit": "-1"},
        {"limit": "501"},
        {"limit": "1e3"},
        {"limit": "²"},
        {"limit": " 5"},
        {"updated_since": "2026-02-30T00:00:00Z"},
        {"updated_since": "2026-12-01T00:00:00"},
        {"status": "everything"},
        {"include_deleted": "maybe"},
    ],
)
def test_invalid_account_parameters_are_refused(service, params):
    assert _code(service("/accounts", **params)) == (400, "invalid_parameter")


@pytest.mark.parametrize("after", ["x1", "-1", "1.5", "²", "9" * 30])
def test_invalid_event_cursors_are_refused(service, after):
    status, code = _code(service("/events", after=after))
    assert (status, code) in {(400, "invalid_cursor"), (410, "cursor_expired")}


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-02-30", "to": "2026-03-01"},
        {"from": "2026-03-01"},
        {"from": "2026-03-01", "to": "2026-02-01"},
    ],
)
def test_invalid_activity_ranges_are_refused(service, params):
    status, _ = _code(service("/activity/daily", **params))
    assert status == 400


def test_unknown_parameters_change_nothing(service):
    UserFactory()
    plain = service("/accounts").json()
    noisy = service("/accounts", fields="email,password", expand="user", is_staff="true").json()
    assert noisy == plain


RESTRICTED = {
    "email",
    "password",
    "first_name",
    "last_name",
    "name",
    "timezone",
    "locale",
    "is_staff",
    "is_superuser",
    "last_login",
    "consent",
    "habits",
}


def _keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in _keys(v)}
    return set()


def test_restricted_fields_are_never_exposed(service):
    user = UserFactory(email="restricted-field-probe@example.test")
    bodies = [
        service("/accounts").content,
        service(f"/accounts/{user.pk}").content,
        service("/events").content,
    ]
    for raw in bodies:
        assert b"restricted-field-probe" not in raw
        assert not RESTRICTED & _keys(json.loads(raw))
