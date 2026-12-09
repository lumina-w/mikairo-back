import time
import uuid
from datetime import date, timedelta

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.services.deletion import purge_due_accounts
from accounts.tests.factories import UserFactory
from commercial.models import ActivityDaily, CommercialEvent, InternalAccessLog
from commercial.tests.conftest import BASE

pytestmark = pytest.mark.django_db


def problem_code(response):
    assert response["Content-Type"] == "application/problem+json"
    return response.json()["code"]


# --------------------------------------------------------------- switch and auth


def test_namespace_answers_404_while_disabled(settings, make_token, internal_api):
    settings.INTERNAL_COMMERCIAL_API_ENABLED = False
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token()}")
    response = client.get(f"{BASE}/meta")
    assert response.status_code == 404
    assert not InternalAccessLog.objects.exists()


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"exp": int(time.time()) - 120, "iat": int(time.time()) - 180}, "token_expired"),
        ({"aud": "mikairo:prod"}, "invalid_audience"),
        ({"iss": "someone-else"}, "invalid_audience"),
        ({"_kid": "unknown"}, "unknown_key"),
        ({"jti": None}, "unauthenticated"),
        ({"exp": int(time.time()) + 600}, "token_expired"),
    ],
)
def test_bad_assertions_are_refused(internal_api, make_token, overrides, code):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(**overrides)}")
    response = client.get(f"{BASE}/meta")
    assert response.status_code == 401
    assert problem_code(response) == code


def test_assertion_signed_by_another_key_is_refused(internal_api, make_token):
    token = make_token(_key=Ed25519PrivateKey.generate())
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert client.get(f"{BASE}/meta").status_code == 401


def test_missing_token_and_user_session_are_refused(internal_api, api_client, user):
    assert problem_code(api_client.get(f"{BASE}/meta")) == "unauthenticated"
    api_client.force_login(user)
    response = api_client.get(f"{BASE}/meta")
    assert response.status_code == 401


def test_replayed_assertion_is_refused(service, make_token):
    token = make_token()
    assert service("/meta", token=token).status_code == 200
    response = service("/meta", token=token)
    assert response.status_code == 401
    assert problem_code(response) == "replayed_token"


def test_replay_cache_down_fails_closed(service, monkeypatch):
    def broken(*args, **kwargs):
        raise ConnectionError

    monkeypatch.setattr(cache, "add", broken)
    response = service("/meta")
    assert response.status_code == 503
    assert problem_code(response) == "unavailable"


def test_missing_scope_is_forbidden(service, make_token):
    token = make_token(scope="commercial.meta:read")
    response = service("/accounts", token=token)
    assert response.status_code == 403
    assert problem_code(response) == "insufficient_scope"


def test_only_get_and_head(internal_api, make_token):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token()}")
    response = client.post(f"{BASE}/meta", {})
    assert response.status_code == 405
    assert problem_code(response) == "method_not_allowed"


def test_cloudflare_access_assertion_is_required_when_configured(
    internal_api, make_token, monkeypatch
):
    internal_api.CF_ACCESS_AUD = "aud-tag"
    internal_api.CF_ACCESS_TEAM_DOMAIN = "team.example"
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token()}")
    assert problem_code(client.get(f"{BASE}/meta")) == "unauthenticated"

    import jwt as real_jwt

    original_decode = real_jwt.decode
    verified = []

    class FakeJwks:
        def get_signing_key_from_jwt(self, token):
            return type("Key", (), {"key": "edge-key"})()

    def decode(token, key=None, *args, **kwargs):
        if token == "cf-token":
            verified.append((key, kwargs["audience"], kwargs["issuer"]))
            return {}
        if token == "forged-cf-token":
            raise real_jwt.InvalidSignatureError
        return original_decode(token, key, *args, **kwargs)

    monkeypatch.setattr("commercial.authentication._cf_jwks", lambda team: FakeJwks())
    monkeypatch.setattr("commercial.authentication.jwt.decode", decode)
    client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {make_token()}", HTTP_CF_ACCESS_JWT_ASSERTION="cf-token"
    )
    assert client.get(f"{BASE}/meta").status_code == 200
    assert verified == [("edge-key", "aud-tag", "https://team.example")]
    client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {make_token()}",
        HTTP_CF_ACCESS_JWT_ASSERTION="forged-cf-token",
    )
    assert client.get(f"{BASE}/meta").status_code == 401


def test_private_network_requires_the_proxy_hop_header(internal_api, make_token):
    internal_api.INTERNAL_COMMERCIAL_EDGE = "private-network"
    internal_api.CF_ACCESS_AUD = "aud-tag"  # ignored in this mode
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token()}")
    assert problem_code(client.get(f"{BASE}/meta")) == "unauthenticated"
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token()}", HTTP_X_KAIRO_INTERNAL_HOP="0")
    assert client.get(f"{BASE}/meta").status_code == 401
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token()}", HTTP_X_KAIRO_INTERNAL_HOP="1")
    assert client.get(f"{BASE}/meta").status_code == 200
    # The hop header never replaces the Lúmina OS assertion.
    client.credentials(HTTP_X_KAIRO_INTERNAL_HOP="1")
    assert client.get(f"{BASE}/meta").status_code == 401


def test_throttle_per_key(service, monkeypatch):
    from commercial.views import InternalThrottle

    monkeypatch.setattr(InternalThrottle, "THROTTLE_RATES", {"internal": "2/min"})
    assert service("/meta").status_code == 200
    assert service("/meta").status_code == 200
    response = service("/meta")
    assert response.status_code == 429
    assert problem_code(response) == "rate_limited"
    assert response["Retry-After"]


# --------------------------------------------------------------- resources


def test_meta_and_health(service):
    UserFactory()
    meta = service("/meta").json()
    assert meta["product"] == "mikairo"
    assert meta["environment"] == "dev"
    assert meta["capabilities"] == [
        "accounts",
        "events",
        "activity",
        "profile",
        "plans",
        "subscriptions",
        "payments",
    ]
    assert meta["reporting_timezone"] == "America/Bogota"
    health = service("/health").json()
    assert health["status"] == "ok"
    assert (
        int(health["latest_event_sequence"]) == CommercialEvent.objects.latest("sequence").sequence
    )


def test_subscriptions_and_payments_are_empty_until_mikairo_charges(service):
    for path in ("/subscriptions", "/payments"):
        response = service(path)
        assert response.status_code == 200, path
        assert response.json() == {"data": [], "page": {"next_cursor": None, "has_more": False}}


def test_billing_lists_validate_their_parameters(service):
    for path in ("/subscriptions", "/payments"):
        assert problem_code(service(path, status="nope")) == "invalid_parameter"
        assert problem_code(service(path, limit=0)) == "invalid_parameter"
        assert problem_code(service(path, cursor="x")) == "invalid_cursor"
        assert problem_code(service(path, updated_since="yesterday")) == "invalid_parameter"
    assert service("/subscriptions", status="active").status_code == 200
    assert service("/payments", status="refunded").status_code == 200


def test_billing_needs_its_scopes(service, make_token):
    def reader():
        return make_token(scope="commercial.subscriptions:read")

    assert service("/plans", token=reader()).status_code == 200
    assert service("/subscriptions", token=reader()).status_code == 200
    assert problem_code(service("/payments", token=reader())) == "insufficient_scope"
    accounts_only = make_token(scope="commercial.accounts:read")
    assert problem_code(service("/plans", token=accounts_only)) == "insufficient_scope"


def test_plans_come_from_the_catalog_one_per_paid_interval(service):
    from decimal import Decimal

    from catalog.models import CatalogPlan, CatalogPlanPrice

    free = CatalogPlan.objects.create(
        code="free", status="active", pricing_mode="free", name={"en": "Free"}, sort_order=1
    )
    CatalogPlanPrice.objects.create(plan=free, currency="COP", interval="month", amount=0)
    pro = CatalogPlan.objects.create(
        code="pro", status="active", pricing_mode="paid", name={"en": "Pro"}, sort_order=2
    )
    for currency, interval, amount in (
        ("COP", "month", "19900.00"),
        ("USD", "month", "5.99"),
        ("COP", "year", "169900.00"),
        ("USD", "year", "49.99"),
    ):
        CatalogPlanPrice.objects.create(
            plan=pro, currency=currency, interval=interval, amount=Decimal(amount)
        )
    CatalogPlan.objects.create(code="beta", status="draft", pricing_mode="paid", name={"en": "B"})
    old = CatalogPlan.objects.create(
        code="legacy", status="archived", pricing_mode="paid", name={"en": "Legacy"}, sort_order=3
    )
    CatalogPlanPrice.objects.create(plan=old, currency="USD", interval="month", amount=4)

    plans = {p["code"]: p for p in service("/plans").json()["data"]}

    assert set(plans) == {"free", "pro_month", "pro_year", "legacy"}
    assert plans["free"] == {
        "code": "free",
        "name": "Free",
        "is_paid": False,
        "active": True,
        "billing_interval": None,
        "interval_count": None,
        "prices": [],
        "custom_pricing": False,
    }
    assert plans["pro_month"]["prices"] == [
        {"amount_minor": 1990000, "currency": "COP"},
        {"amount_minor": 599, "currency": "USD"},
    ]
    assert plans["pro_year"]["billing_interval"] == "year"
    assert plans["pro_year"]["prices"][0] == {"amount_minor": 16990000, "currency": "COP"}
    legacy = plans["legacy"]
    assert (legacy["is_paid"], legacy["active"], legacy["billing_interval"]) == (
        True,
        False,
        "month",
    )


def test_accounts_page_with_cursor_and_filters(service):
    users = [UserFactory() for _ in range(3)]
    pending = users[2]
    pending.deleted_at = timezone.now()
    pending.is_active = False
    pending.save()
    first = service("/accounts", limit=1).json()
    assert len(first["data"]) == 1 and first["page"]["has_more"] is True
    second = service("/accounts", limit=5, cursor=first["page"]["next_cursor"]).json()
    ids = {a["id"] for a in first["data"] + second["data"]}
    assert ids == {str(users[0].pk), str(users[1].pk)}
    assert second["page"]["has_more"] is False
    deleted = service("/accounts", status="deleted").json()["data"]
    assert [a["id"] for a in deleted] == [str(pending.pk)]
    assert len(service("/accounts", include_deleted="true").json()["data"]) == 3
    assert problem_code(service("/accounts", cursor="garbage")) == "invalid_cursor"
    assert problem_code(service("/accounts", limit=501)) == "invalid_parameter"
    assert problem_code(service("/accounts", updated_since="yesterday")) == "invalid_parameter"


def test_account_detail_and_tombstone(service):
    user = UserFactory()
    assert service(f"/accounts/{user.pk}").json()["status"] == "active"
    user.purge_after = timezone.now() - timedelta(seconds=1)
    user.deleted_at = timezone.now()
    user.is_active = False
    user.save()
    purge_due_accounts()
    tombstone = service(f"/accounts/{user.pk}").json()
    assert tombstone["erased"] is True and tombstone["status"] == "deleted"
    assert tombstone["created_at"]
    assert problem_code(service(f"/accounts/{uuid.uuid4()}")) == "not_found"
    assert problem_code(service("/accounts/not-a-uuid")) == "not_found"


def test_events_are_paged_up_to_the_watermark_and_expired_cursors_are_gone(service):
    users = [UserFactory() for _ in range(3)]
    page = service("/events", limit=2).json()
    assert [e["type"] for e in page["data"]] == ["account.created"] * 2
    assert page["page"]["has_more"] is True
    rest = service("/events", after=page["page"]["next_cursor"]).json()
    assert [e["account_id"] for e in rest["data"]] == [str(users[2].pk)]
    idle = service("/events", after=rest["page"]["next_cursor"]).json()
    assert idle["data"] == [] and idle["page"]["next_cursor"] == rest["page"]["next_cursor"]
    filtered = service("/events", types="account.deleted").json()
    assert filtered["data"] == []
    first_sequence = page["data"][0]["sequence"]
    CommercialEvent.objects.filter(sequence=int(first_sequence)).delete()
    response = service("/events", after=first_sequence)
    assert response.status_code == 410
    assert problem_code(response) == "cursor_expired"
    assert problem_code(service("/events", after="x1")) == "invalid_cursor"
    assert problem_code(service("/events", types="user.created")) == "invalid_parameter"


def test_activity_rows_and_range_limits(service):
    day = date(2026, 11, 20)
    ActivityDaily.objects.create(
        date=day,
        registered_users=4,
        new_users=1,
        active_users_1d=1,
        active_users_7d=2,
        active_users_30d=3,
        active_accounts_30d=3,
        features=[{"key": "habits", "active_accounts_30d": 2, "events_1d": 1}],
        computed_at=timezone.now(),
    )
    rows = service("/activity/daily", **{"from": "2026-11-01", "to": "2026-11-30"}).json()["data"]
    assert rows[0]["date"] == "2026-11-20" and rows[0]["registered_users"] == 4
    too_long = service("/activity/daily", **{"from": "2026-01-01", "to": "2026-12-31"})
    assert problem_code(too_long) == "range_too_large"
    assert problem_code(service("/activity/daily", **{"from": "2026-11-02", "to": "2026-11-01"}))
    assert problem_code(service("/activity/daily")) == "invalid_parameter"


def test_every_request_is_logged_without_the_token(service, make_token):
    token = make_token()
    service("/meta", token=token)
    service("/accounts", token=make_token(scope="commercial.meta:read"))
    rows = list(InternalAccessLog.objects.order_by("id"))
    assert [(r.path, r.status, r.kid) for r in rows] == [
        (f"{BASE}/meta", 200, "k1"),
        (f"{BASE}/accounts", 403, "k1"),
    ]
    assert all(token not in r.jti_hash and len(r.jti_hash) == 64 for r in rows)


def test_a_refused_assertion_logs_the_kid_it_claims(service, make_token):
    """Standard 15.3 step 4: use of a retired key must be traceable."""
    service("/meta", token=make_token(_kid="retired-2026"))
    service("/meta", token=make_token(_kid="evil\nkid" + "x" * 80))
    service("/meta", token="not-a-jwt")
    rows = list(InternalAccessLog.objects.order_by("id"))
    assert [(r.status, r.kid, r.jti_hash) for r in rows] == [
        (401, "retired-2026", ""),
        (401, "evilkid" + "x" * 57, ""),
        (401, "", ""),
    ]


def test_responses_are_not_cached(service):
    assert service("/meta")["Cache-Control"] == "no-store"


def test_production_refuses_to_enable_the_api_without_both_layers(monkeypatch):
    import importlib

    from django.core.exceptions import ImproperlyConfigured

    for name, value in {
        "ALLOWED_HOSTS": "app.example",
        "CSRF_TRUSTED_ORIGINS": "https://app.example",
        "CORS_ALLOWED_ORIGINS": "https://app.example",
        "AUDIT_HASH_KEY": "k",
        "ADMIN_URL_PATH": "admin-x",
        "CALENDAR_TOKEN_KEYS": settings.CALENDAR_TOKEN_KEYS[0],
        "INTERNAL_COMMERCIAL_API_ENABLED": "true",
    }.items():
        monkeypatch.setenv(name, value)
    for name in ("INTERNAL_COMMERCIAL_PUBLIC_KEYS", "CF_ACCESS_AUD", "CF_ACCESS_TEAM_DOMAIN"):
        monkeypatch.delenv(name, raising=False)
    base = importlib.import_module("config.settings.base")
    try:
        importlib.reload(base)
        with pytest.raises(ImproperlyConfigured, match="CF_ACCESS_AUD"):
            importlib.reload(importlib.import_module("config.settings.production"))
    finally:
        monkeypatch.delenv("INTERNAL_COMMERCIAL_API_ENABLED")
        importlib.reload(base)


def _production_settings_env(monkeypatch, extra):
    import importlib

    for name, value in {
        "ALLOWED_HOSTS": "app.example",
        "CSRF_TRUSTED_ORIGINS": "https://app.example",
        "CORS_ALLOWED_ORIGINS": "https://app.example",
        "AUDIT_HASH_KEY": "k",
        "ADMIN_URL_PATH": "admin-x",
        "CALENDAR_TOKEN_KEYS": settings.CALENDAR_TOKEN_KEYS[0],
        "INTERNAL_COMMERCIAL_API_ENABLED": "true",
        "INTERNAL_COMMERCIAL_PUBLIC_KEYS": '{"k1": "pem"}',
        "INTERNAL_COMMERCIAL_AUDIENCE": "mikairo:prod",
        "INTERNAL_COMMERCIAL_ISSUER": "lumina-os:prod",
        **extra,
    }.items():
        monkeypatch.setenv(name, value)
    for name in ("CF_ACCESS_AUD", "CF_ACCESS_TEAM_DOMAIN"):
        monkeypatch.delenv(name, raising=False)
    return importlib.import_module("config.settings.base")


def test_production_private_network_needs_no_cloudflare_access(monkeypatch):
    import importlib

    from django.core.exceptions import ImproperlyConfigured

    base = _production_settings_env(monkeypatch, {"INTERNAL_COMMERCIAL_EDGE": "private-network"})
    try:
        importlib.reload(base)
        production = importlib.reload(importlib.import_module("config.settings.production"))
        assert production.INTERNAL_COMMERCIAL_EDGE == "private-network"
        monkeypatch.setenv("INTERNAL_COMMERCIAL_EDGE", "none")
        importlib.reload(base)
        with pytest.raises(ImproperlyConfigured, match="INTERNAL_COMMERCIAL_EDGE"):
            importlib.reload(importlib.import_module("config.settings.production"))
    finally:
        for name in ("INTERNAL_COMMERCIAL_API_ENABLED", "INTERNAL_COMMERCIAL_EDGE"):
            monkeypatch.delenv(name, raising=False)
        importlib.reload(base)
