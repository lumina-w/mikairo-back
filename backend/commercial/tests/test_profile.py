"""`GET /profile` (contract 1.1.0): built from the catalog records Lúmina OS edits (ADR 0017)."""

from datetime import date

import pytest

from catalog.models import ProductTechnicalProfile
from catalog.selectors.catalog import get_or_create_product_profile

pytestmark = pytest.mark.django_db


@pytest.fixture
def configured_profile():
    product = get_or_create_product_profile()
    product.summary = {"es": "  Resumen  ", "en": "Summary"}
    product.value_proposition = {
        "headline": {"es": "Titular.", "en": "Headline"},
        "subheadline": {"es": "Subtitular", "en": "Subheadline"},
        "differentiators": [],
        "audiences": [],
    }
    product.save()
    ProductTechnicalProfile.objects.create(
        commercial_status="beta",
        in_production=False,
        launched_on=date(2026, 11, 30),
        repositories=[
            {"code": "api", "name": "example/api", "role": "backend", "url": "https://git.test/api"}
        ],
        surfaces=[
            {"code": "p_app", "environment": "prod", "kind": "app", "url": "https://app.test"},
            {"code": "p_api", "environment": "prod", "kind": "api", "url": "https://api.test"},
            {"code": "p_land", "environment": "prod", "kind": "landing", "url": "https://w.test"},
            {
                "code": "l_app",
                "environment": "local",
                "kind": "app",
                "url": "http://localhost:5173",
            },
        ],
        clients=[{"name": "Client A", "url": None, "segment": "pilot"}],
        links=[{"kind": "design", "label": "Design", "url": "https://design.test"}],
    )


def test_empty_records_are_null_or_empty(service, settings):
    settings.APP_NAME = "TestApp"
    body = service("/profile").json()
    assert body["product"] == "mikairo"
    assert body["display_name"] == "TestApp"
    for key in ("commercial_status", "in_production", "launched_on"):
        assert body[key] is None, key
    assert body["environments"] == body["clients"] == body["links"] == []


def test_catalog_values_are_served(service, configured_profile):
    body = service("/profile").json()
    assert body["summary"] == "Resumen"
    assert body["value_proposition"] == "Titular. Subtitular."
    assert body["commercial_status"] == "beta"
    assert body["in_production"] is False
    assert body["launched_on"] == "2026-11-30"
    assert body["environments"] == [
        {
            "name": "prod",
            "app_url": "https://app.test",
            "docs_url": None,
            "api_url": "https://api.test",
        },
        {"name": "local", "app_url": "http://localhost:5173", "docs_url": None, "api_url": None},
    ]
    assert body["clients"] == [{"name": "Client A", "url": None, "segment": "pilot"}]
    assert body["links"] == [
        {"kind": "design", "label": "Design", "url": "https://design.test"},
        {"kind": "repository", "label": "example/api", "url": "https://git.test/api"},
    ]


def test_profile_needs_the_meta_scope(service, make_token, configured_profile):
    response = service("/profile", token=make_token(scope="commercial.accounts:read"))
    assert response.status_code == 403
    assert response.json()["code"] == "insufficient_scope"
