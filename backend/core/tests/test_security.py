"""Headers, CORS, hashing and secrets (docs/security in mikairo-docs)."""

import importlib
import logging

import pytest
from cryptography.fernet import Fernet

from core import crypto
from core.audit import client_ip, record, user_ref
from core.logging import JsonFormatter, ScrubFilter
from core.models import AuditAction, AuditLog

pytestmark = pytest.mark.django_db


def test_production_hashes_with_argon2():
    base = importlib.import_module("config.settings.base")
    assert base.PASSWORD_HASHERS[0] == "django.contrib.auth.hashers.Argon2PasswordHasher"


def test_production_settings_fail_closed(monkeypatch):
    for name in ("ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS", "CORS_ALLOWED_ORIGINS", "AUDIT_HASH_KEY"):
        monkeypatch.delenv(name, raising=False)
    import environ

    with pytest.raises(environ.ImproperlyConfigured):
        importlib.reload(importlib.import_module("config.settings.production"))


def test_cors_allows_only_the_pwa_origin(api_client):
    allowed = api_client.options(
        "/api/v1/me",
        HTTP_ORIGIN="http://app.testserver",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="PATCH",
    )
    assert allowed["Access-Control-Allow-Origin"] == "http://app.testserver"
    assert allowed["Access-Control-Allow-Credentials"] == "true"
    denied = api_client.options(
        "/api/v1/me", HTTP_ORIGIN="https://evil.example", HTTP_ACCESS_CONTROL_REQUEST_METHOD="PATCH"
    )
    assert "Access-Control-Allow-Origin" not in denied


def test_security_headers(auth_client, client, settings):
    response = auth_client.get("/api/v1/me")
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"
    admin = client.get("/" + settings.ADMIN_URL_PATH + "login/")
    assert "frame-ancestors 'none'" in admin["Content-Security-Policy"]
    assert admin["X-Frame-Options"] == "DENY"


def test_session_cookie_flags(settings):
    base = importlib.import_module("config.settings.base")
    assert base.SESSION_COOKIE_HTTPONLY is True
    assert base.SESSION_COOKIE_SAMESITE == "Lax"
    prod_flags = ("SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE")
    assert all(getattr(base, flag) for flag in prod_flags)


def test_multifernet_rotation(settings):
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    settings.CALENDAR_TOKEN_KEYS = [old]
    token = crypto.encrypt("refresh-token")
    settings.CALENDAR_TOKEN_KEYS = [new, old]
    assert crypto.decrypt(token) == "refresh-token"
    rotated = crypto.rotate(token)
    settings.CALENDAR_TOKEN_KEYS = [new]
    assert crypto.decrypt(rotated) == "refresh-token"


def test_audit_hashes_ip_and_agent(rf, user):
    request = rf.get("/", REMOTE_ADDR="203.0.113.7", HTTP_USER_AGENT="Browser/1.0")
    record(AuditAction.LOGIN, user=user, request=request)
    row = AuditLog.objects.get()
    assert row.ip_hash and "203.0.113.7" not in row.ip_hash
    assert row.user_agent_hash and row.user_ref == user_ref(user.pk)


def test_client_ip_uses_the_last_forwarded_hop(rf):
    request = rf.get("/", HTTP_X_FORWARDED_FOR="1.1.1.1, 198.51.100.2", REMOTE_ADDR="10.0.0.1")
    assert client_ip(request) == "198.51.100.2"


@pytest.mark.parametrize("forged", ["203.0.113.1", "203.0.113.2, 203.0.113.3"])
def test_anonymous_throttle_ignores_forged_forwarded_hops(rf, forged):
    from core.throttling import AnonThrottle

    request = rf.get("/", HTTP_X_FORWARDED_FOR=f"{forged}, 198.51.100.2", REMOTE_ADDR="10.0.0.1")
    assert AnonThrottle().get_ident(request) == "198.51.100.2"


def test_logs_scrub_secrets_and_emails():
    record_ = logging.makeLogRecord(
        {"msg": "login for ana@example.com", "token": "abc", "path": "/api/v1/me", "args": ()}
    )
    ScrubFilter().filter(record_)
    output = JsonFormatter().format(record_)
    assert "ana@example.com" not in output and "abc" not in output
    assert "/api/v1/me" in output
