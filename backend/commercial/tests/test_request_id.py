"""Request correlation with Lúmina OS (LW-STD-IPI IPI-OBS-05, IPI-ERR-02)."""

import uuid

import pytest
from rest_framework.test import APIClient

from commercial.models import InternalAccessLog
from commercial.problems import resolve_request_id
from commercial.tests.conftest import BASE

pytestmark = pytest.mark.django_db


def _client(token=None, request_id=None):
    client = APIClient()
    headers = {}
    if token:
        headers["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    if request_id is not None:
        headers["HTTP_X_REQUEST_ID"] = request_id
    client.credentials(**headers)
    return client


def _is_uuid4(value):
    return uuid.UUID(value).version == 4 and str(uuid.UUID(value)) == value


def test_valid_request_id_is_stored_and_echoed(internal_api, make_token):
    rid = str(uuid.uuid4())
    response = _client(make_token(), rid).get(f"{BASE}/meta")
    assert response.status_code == 200
    assert response["X-Request-ID"] == rid
    assert str(InternalAccessLog.objects.get().request_id) == rid


def test_uppercase_uuid_is_accepted_in_canonical_form(internal_api, make_token):
    rid = str(uuid.uuid4())
    response = _client(make_token(), rid.upper()).get(f"{BASE}/meta")
    assert response["X-Request-ID"] == rid


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "not-a-uuid",
        "<script>alert(1)</script>",
        "{12345678-1234-5678-1234-567812345678}",
        "urn:uuid:12345678-1234-5678-1234-567812345678",
        "12345678123456781234567812345678",
        "12345678-1234-5678-1234-567812345678\r\nX-Injected: 1",
        "a" * 5000,
    ],
)
def test_invalid_request_id_is_replaced_by_a_generated_uuid4(internal_api, make_token, raw):
    response = _client(make_token(), raw).get(f"{BASE}/meta")
    echoed = response["X-Request-ID"]
    assert echoed != raw and _is_uuid4(echoed)
    assert str(InternalAccessLog.objects.get().request_id) == echoed


def test_missing_request_id_is_generated_per_request(internal_api, make_token):
    first = _client(make_token()).get(f"{BASE}/meta")["X-Request-ID"]
    second = _client(make_token()).get(f"{BASE}/meta")["X-Request-ID"]
    assert _is_uuid4(first) and _is_uuid4(second) and first != second


def test_resolve_request_id_only_returns_parsed_values():
    rid = "12345678-1234-5678-1234-567812345678"
    assert resolve_request_id(rid) == rid
    assert resolve_request_id(None) != rid
    assert _is_uuid4(resolve_request_id(rid + " "))


@pytest.mark.parametrize(
    ("make_request", "status", "code"),
    [
        (lambda c, t: c(None).get(f"{BASE}/meta"), 401, "unauthenticated"),
        (lambda c, t: c(t(scope="")).get(f"{BASE}/accounts"), 403, "insufficient_scope"),
        (lambda c, t: c(t()).get(f"{BASE}/accounts/{uuid.uuid4()}"), 404, "not_found"),
        (lambda c, t: c(t()).get(f"{BASE}/no-such-resource"), 404, "not_found"),
        (lambda c, t: c(t()).get(f"{BASE}/plans"), 404, "capability_not_supported"),
        (lambda c, t: c(t()).post(f"{BASE}/meta"), 405, "method_not_allowed"),
        (lambda c, t: c(t()).get(f"{BASE}/accounts", {"limit": 0}), 400, "invalid_parameter"),
    ],
)
def test_every_problem_carries_the_request_id(internal_api, make_token, make_request, status, code):
    rid = str(uuid.uuid4())
    response = make_request(lambda token: _client(token, rid), make_token)
    assert response.status_code == status
    assert response["Content-Type"] == "application/problem+json"
    body = response.json()
    assert body["code"] == code
    assert body["request_id"] == rid
    assert response["X-Request-ID"] == rid
    assert str(InternalAccessLog.objects.get().request_id) == rid


def test_rate_limited_problem_carries_the_request_id(internal_api, make_token, monkeypatch):
    from commercial.views import InternalThrottle

    monkeypatch.setattr(InternalThrottle, "THROTTLE_RATES", {"internal": "1/min"})
    _client(make_token()).get(f"{BASE}/meta")
    rid = str(uuid.uuid4())
    response = _client(make_token(), rid).get(f"{BASE}/meta")
    assert response.status_code == 429
    assert response.json()["request_id"] == rid


def test_disabled_namespace_still_answers_with_a_request_id(internal_api, make_token):
    internal_api.INTERNAL_COMMERCIAL_API_ENABLED = False
    rid = str(uuid.uuid4())
    response = _client(make_token(), rid).get(f"{BASE}/meta")
    assert response.status_code == 404
    assert response.json()["request_id"] == rid
    assert not InternalAccessLog.objects.exists()


def test_unexpected_error_is_a_bare_internal_error_with_the_request_id(
    internal_api, make_token, monkeypatch
):
    def boom(*args, **kwargs):
        raise RuntimeError("secret detail that must not leak")

    monkeypatch.setattr("commercial.views.committed_watermark", boom)
    rid = str(uuid.uuid4())
    response = _client(make_token(), rid).get(f"{BASE}/health")
    assert response.status_code == 500
    assert response["Content-Type"] == "application/problem+json"
    body = response.json()
    assert set(body) == {"type", "title", "status", "code", "request_id"}
    assert body["code"] == "internal_error" and body["request_id"] == rid
    assert "secret" not in response.content.decode()
    assert response["X-Request-ID"] == rid
    row = InternalAccessLog.objects.get()
    assert row.status == 500 and str(row.request_id) == rid


def test_unavailable_carries_no_detail(internal_api, make_token, monkeypatch):
    from django.core.cache import cache

    def broken(*args, **kwargs):
        raise ConnectionError

    monkeypatch.setattr(cache, "add", broken)
    rid = str(uuid.uuid4())
    response = _client(make_token(), rid).get(f"{BASE}/meta")
    assert response.status_code == 503
    body = response.json()
    assert set(body) == {"type", "title", "status", "code", "request_id"}
    assert body["code"] == "unavailable" and body["request_id"] == rid
