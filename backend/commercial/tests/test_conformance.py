"""LW-STD-IPI section 17 checks not covered elsewhere (map: docs/security.md).

IPI-TEST-01: the negative authentication matrix on every internal endpoint.
IPI-TEST-04: every method other than GET and HEAD answers 405 with `Allow`.
IPI-TEST-06: `updated_since` and the `(updated_at, id)` order across pages.
"""

import time
import uuid
from datetime import timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.tests.factories import UserFactory
from commercial.tests.conftest import BASE, _public_pem

pytestmark = pytest.mark.django_db

ENDPOINTS = [
    ("/meta", {}, "commercial.meta:read"),
    ("/health", {}, "commercial.meta:read"),
    ("/accounts", {}, "commercial.accounts:read"),
    (f"/accounts/{uuid.UUID(int=1)}", {}, "commercial.accounts:read"),
    ("/events", {}, "commercial.events:read"),
    ("/activity/daily", {"from": "2026-11-01", "to": "2026-11-30"}, "commercial.activity:read"),
    ("/plans", {}, "commercial.subscriptions:read"),
    ("/subscriptions", {}, "commercial.subscriptions:read"),
    ("/payments", {}, "commercial.payments:read"),
    ("/no-such-resource", {}, None),
]
ENDPOINT_IDS = [path for path, _params, _scope in ENDPOINTS]


def _get(path, params, token=None, client=None):
    client = client or APIClient()
    if token is not None:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client.get(f"{BASE}{path}", params)


def _refused(response, status, code):
    assert response.status_code == status
    assert response["Content-Type"] == "application/problem+json"
    body = response.json()
    assert body["code"] == code
    assert body["status"] == status
    return body


def _tampered(token: str) -> str:
    head, payload, signature = token.split(".")
    flipped = ("A" if signature[0] != "A" else "B") + signature[1:]
    return f"{head}.{payload}.{flipped}"


# --------------------------------------------------------------- IPI-TEST-01

AUTH_CASES = {
    "expired": (
        lambda make: make(exp=int(time.time()) - 120, iat=int(time.time()) - 180),
        "token_expired",
    ),
    "wrong_aud": (lambda make: make(aud="terracore:dev"), "invalid_audience"),
    "wrong_iss": (lambda make: make(iss="someone-else"), "invalid_audience"),
    "unknown_kid": (lambda make: make(_kid="k9"), "unknown_key"),
    "tampered_signature": (lambda make: _tampered(make()), "unauthenticated"),
    "foreign_key": (lambda make: make(_key=Ed25519PrivateKey.generate()), "unauthenticated"),
    # Mikairo users authenticate with a session only (HEADLESS_CLIENTS = ("browser",));
    # a token minted like a user JWT, with the project's own secret, is still refused.
    "user_style_jwt": (
        lambda make: jwt.encode(
            {"sub": "1", "exp": int(time.time()) + 60}, settings.SECRET_KEY, algorithm="HS256"
        ),
        "unknown_key",
    ),
}


@pytest.mark.parametrize(("path", "params", "scope"), ENDPOINTS, ids=ENDPOINT_IDS)
@pytest.mark.parametrize("case", list(AUTH_CASES))
def test_bad_assertions_are_refused_on_every_endpoint(
    internal_api, make_token, path, params, scope, case
):
    build, code = AUTH_CASES[case]
    _refused(_get(path, params, build(make_token)), 401, code)


@pytest.mark.parametrize(("path", "params", "scope"), ENDPOINTS, ids=ENDPOINT_IDS)
def test_no_token_and_user_session_are_refused_on_every_endpoint(
    internal_api, user, path, params, scope
):
    _refused(_get(path, params), 401, "unauthenticated")
    client = APIClient()
    client.force_login(user)
    _refused(_get(path, params, client=client), 401, "unauthenticated")


@pytest.mark.parametrize(("path", "params", "scope"), ENDPOINTS, ids=ENDPOINT_IDS)
def test_replayed_jti_is_refused_on_every_endpoint(internal_api, make_token, path, params, scope):
    token = make_token()
    assert _get(path, params, token).status_code != 401
    _refused(_get(path, params, token), 401, "replayed_token")


@pytest.mark.parametrize(("path", "params", "scope"), ENDPOINTS, ids=ENDPOINT_IDS)
def test_revoked_kid_is_refused_on_every_endpoint(
    internal_api, make_token, signing_key, path, params, scope
):
    """IPI-SEC-05: two keys at once; removing one from configuration revokes it."""
    second = Ed25519PrivateKey.generate()
    internal_api.INTERNAL_COMMERCIAL_PUBLIC_KEYS = {
        "k1": _public_pem(signing_key),
        "k2": _public_pem(second),
    }
    assert _get(path, params, make_token()).status_code != 401
    assert _get(path, params, make_token(_kid="k2", _key=second)).status_code != 401
    internal_api.INTERNAL_COMMERCIAL_PUBLIC_KEYS = {"k2": _public_pem(second)}
    _refused(_get(path, params, make_token()), 401, "unknown_key")
    assert _get(path, params, make_token(_kid="k2", _key=second)).status_code != 401


@pytest.mark.parametrize(
    ("path", "params", "scope"),
    [e for e in ENDPOINTS if e[2]],
    ids=[e[0] for e in ENDPOINTS if e[2]],
)
def test_missing_scope_is_forbidden_on_every_scoped_endpoint(
    internal_api, make_token, path, params, scope
):
    others = " ".join(
        s
        for s in (
            "commercial.meta:read",
            "commercial.accounts:read",
            "commercial.events:read",
            "commercial.activity:read",
            "commercial.contacts:read",
        )
        if s != scope
    )
    _refused(_get(path, params, make_token(scope=others)), 403, "insufficient_scope")


@pytest.mark.parametrize(("path", "params", "scope"), ENDPOINTS, ids=ENDPOINT_IDS)
def test_staging_assertion_is_refused_by_production(internal_api, make_token, path, params, scope):
    """IPI-SEC-15: an `aud` of another environment never passes."""
    internal_api.INTERNAL_COMMERCIAL_AUDIENCE = "mikairo:prod"
    internal_api.INTERNAL_COMMERCIAL_ISSUER = "lumina-os:prod"
    stg = make_token(aud="mikairo:stg", iss="lumina-os:prod")
    _refused(_get(path, params, stg), 401, "invalid_audience")
    stg_issuer = make_token(aud="mikairo:prod", iss="lumina-os:stg")
    _refused(_get(path, params, stg_issuer), 401, "invalid_audience")
    assert _get(path, params, make_token(aud="mikairo:prod", iss="lumina-os:prod")).status_code in (
        200,
        404,
    )


# --------------------------------------------------------------- IPI-TEST-04


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete", "options"])
@pytest.mark.parametrize(("path", "params", "scope"), ENDPOINTS, ids=ENDPOINT_IDS)
def test_only_get_and_head_are_allowed_on_every_endpoint(
    internal_api, make_token, method, path, params, scope
):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token()}")
    response = getattr(client, method)(f"{BASE}{path}")
    _refused(response, 405, "method_not_allowed")
    assert response["Allow"] == "GET, HEAD"


def test_head_is_served(service, internal_api, make_token):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token()}")
    assert client.head(f"{BASE}/meta").status_code == 200


# --------------------------------------------------------------- IPI-TEST-06


def test_accounts_follow_updated_at_then_id_and_updated_since(service):
    users = [UserFactory() for _ in range(4)]
    base = timezone.now() - timedelta(days=1)
    tied = base + timedelta(minutes=5)
    model = get_user_model()
    model.objects.filter(pk=users[0].pk).update(updated_at=base)
    for user in users[1:]:
        model.objects.filter(pk=user.pk).update(updated_at=tied)
    expected = [str(users[0].pk), *sorted(str(u.pk) for u in users[1:])]

    seen, cursor = [], None
    while True:
        params = {"limit": 1, **({"cursor": cursor} if cursor else {})}
        page = service("/accounts", **params).json()
        seen += [a["id"] for a in page["data"]]
        if not page["page"]["has_more"]:
            break
        cursor = page["page"]["next_cursor"]
    assert seen == expected

    since = tied.isoformat().replace("+00:00", "Z")
    filtered = service("/accounts", updated_since=since).json()["data"]
    assert [a["id"] for a in filtered] == expected[1:]
