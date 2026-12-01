import os
import re
from datetime import UTC, datetime
from urllib.parse import unquote

import pytest
from allauth.account.models import EmailAddress
from django.core import mail
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.tests.factories import UserFactory

PASSWORD = "correct-horse-battery-staple"


@pytest.fixture(autouse=True)
def _isolation(settings, tmp_path):
    settings.EXPORT_STORAGE_PATH = tmp_path / "exports"
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def mid_month(monkeypatch):
    """Pin "now" to mid-month so "the last few days" always fall inside the current month."""
    now = datetime(2026, 11, 18, 12, tzinfo=UTC)
    monkeypatch.setattr("django.utils.timezone.now", lambda: now)
    return now


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def user(db):
    user = UserFactory(password=PASSWORD)
    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
    return user


@pytest.fixture
def other_user(db):
    other = UserFactory(password=PASSWORD)
    EmailAddress.objects.create(user=other, email=other.email, primary=True, verified=True)
    return other


@pytest.fixture
def auth_client(user) -> APIClient:
    client = APIClient()
    client.force_login(user)
    return client


AUTH = "/api/v1/auth/browser/v1"


def login(client, email: str, password: str = PASSWORD):
    return client.post(
        f"{AUTH}/auth/login",
        {"email": email, "password": password},
        content_type="application/json",
    )


def email_key(pattern: str) -> str:
    """Extract the key of the last email's frontend link."""
    body = str(mail.outbox[-1].body)
    match = re.search(pattern + r"([^\s/]+)", body)
    assert match, body
    return unquote(match.group(1))


def redis_url() -> str:
    return os.environ.get("REDIS_URL", "")
