"""`GET /profile` (contract 1.1.0): values only from deployment configuration."""

import json

import pytest
from django.core import checks

from commercial.services.profile import build_profile

pytestmark = pytest.mark.django_db

EMPTY_ENVIRONMENTS = {
    name: {"app_url": None, "docs_url": None, "api_url": None}
    for name in ("prod", "stg", "dev", "local")
}


@pytest.fixture
def unset_profile(settings):
    settings.PRODUCT_PROFILE_SUMMARY = None
    settings.PRODUCT_PROFILE_VALUE_PROPOSITION = None
    settings.PRODUCT_PROFILE_COMMERCIAL_STATUS = None
    settings.PRODUCT_PROFILE_IN_PRODUCTION = None
    settings.PRODUCT_PROFILE_LAUNCHED_ON = None
    settings.PRODUCT_PROFILE_ENVIRONMENTS = {k: dict(v) for k, v in EMPTY_ENVIRONMENTS.items()}
    settings.PRODUCT_PROFILE_CLIENTS = None
    settings.PRODUCT_PROFILE_LINKS = None
    return settings


@pytest.fixture
def configured_profile(unset_profile):
    s = unset_profile
    s.PRODUCT_PROFILE_SUMMARY = "  Example summary  "
    s.PRODUCT_PROFILE_VALUE_PROPOSITION = "Example value"
    s.PRODUCT_PROFILE_COMMERCIAL_STATUS = "beta"
    s.PRODUCT_PROFILE_IN_PRODUCTION = "false"
    s.PRODUCT_PROFILE_LAUNCHED_ON = "2026-11-30"
    s.PRODUCT_PROFILE_ENVIRONMENTS["prod"]["app_url"] = "https://app.example.test"
    s.PRODUCT_PROFILE_ENVIRONMENTS["prod"]["api_url"] = "https://api.example.test"
    s.PRODUCT_PROFILE_ENVIRONMENTS["local"]["app_url"] = "http://localhost:5173"
    s.PRODUCT_PROFILE_CLIENTS = json.dumps([{"name": "Client A", "segment": "pilot"}])
    s.PRODUCT_PROFILE_LINKS = json.dumps(
        [{"kind": "repository", "label": "API", "url": "https://git.example.test/api"}]
    )
    return s


def test_unset_values_are_null_or_empty(service, unset_profile):
    unset_profile.APP_NAME = "TestApp"
    body = service("/profile").json()
    assert body["product"] == "mikairo"
    assert body["display_name"] == "TestApp"
    for key in (
        "summary",
        "value_proposition",
        "commercial_status",
        "in_production",
        "launched_on",
    ):
        assert body[key] is None, key
    assert body["environments"] == body["clients"] == body["links"] == []


def test_configured_values_are_served(service, configured_profile):
    body = service("/profile").json()
    assert body["summary"] == "Example summary"
    assert body["commercial_status"] == "beta"
    assert body["in_production"] is False
    assert body["launched_on"] == "2026-11-30"
    assert body["environments"] == [
        {
            "name": "prod",
            "app_url": "https://app.example.test",
            "docs_url": None,
            "api_url": "https://api.example.test",
        },
        {"name": "local", "app_url": "http://localhost:5173", "docs_url": None, "api_url": None},
    ]
    assert body["clients"] == [{"name": "Client A", "url": None, "segment": "pilot"}]
    assert body["links"][0]["kind"] == "repository"


def test_profile_needs_the_meta_scope(service, make_token, configured_profile):
    response = service("/profile", token=make_token(scope="commercial.accounts:read"))
    assert response.status_code == 403
    assert response.json()["code"] == "insufficient_scope"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("PRODUCT_PROFILE_COMMERCIAL_STATUS", "soon"),
        ("PRODUCT_PROFILE_IN_PRODUCTION", "maybe"),
        ("PRODUCT_PROFILE_LAUNCHED_ON", "2026-02-30"),
        ("PRODUCT_PROFILE_CLIENTS", "not json"),
        ("PRODUCT_PROFILE_CLIENTS", '[{"name": "A", "email": "a@example.test"}]'),
        ("PRODUCT_PROFILE_LINKS", '[{"kind": "repository", "label": "x", "url": "ftp://x"}]'),
        ("PRODUCT_PROFILE_LINKS", '[{"kind": "wiki", "label": "x", "url": "https://x.test"}]'),
    ],
)
def test_misconfiguration_is_unavailable_and_fails_the_check(
    service, configured_profile, name, value
):
    setattr(configured_profile, name, value)
    response = service("/profile")
    assert response.status_code == 503
    assert response.json()["code"] == "unavailable"
    errors = [e for e in checks.run_checks() if e.id == "commercial.E001"]
    assert len(errors) == 1


def test_bad_environment_url_fails(configured_profile):
    configured_profile.PRODUCT_PROFILE_ENVIRONMENTS["stg"]["docs_url"] = "not a url"
    with pytest.raises(ValueError):
        build_profile()


def test_valid_configuration_passes_the_check(configured_profile):
    assert not [e for e in checks.run_checks() if e.id == "commercial.E001"]
