"""Tests for the public read-only catalog API (`/api/v1/public/*`)."""

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from catalog.models import (
    CatalogFaq,
    CatalogFeature,
    CatalogPlan,
    FeatureStatus,
    PlanStatus,
)
from catalog.tests.conftest import PUBLIC_BASE

pytestmark = pytest.mark.django_db


def test_public_product_bilingual_and_lang_resolution():
    call_command("seed_catalog")
    client = APIClient()

    res_all = client.get(f"{PUBLIC_BASE}/product")
    assert res_all.status_code == 200
    assert "ETag" in res_all
    assert "public" in res_all["Cache-Control"]
    body = res_all.json()
    assert body["name"] == "TestApp"
    assert isinstance(body["tagline"], dict)
    assert set(body["tagline"]) == {"es", "en"}
    assert isinstance(body["value_proposition"]["headline"], dict)

    res_es = client.get(f"{PUBLIC_BASE}/product", {"lang": "es"})
    assert res_es.status_code == 200
    assert isinstance(res_es.json()["tagline"], str)
    assert isinstance(res_es.json()["value_proposition"]["headline"], str)

    res_bad = client.get(f"{PUBLIC_BASE}/product", {"lang": "fr"})
    assert res_bad.status_code == 400
    assert res_bad["Content-Type"] == "application/problem+json"


def test_public_etag_returns_304_when_unchanged():
    call_command("seed_catalog")
    client = APIClient()

    first = client.get(f"{PUBLIC_BASE}/parameters")
    assert first.status_code == 200
    etag = first["ETag"]

    second = client.get(f"{PUBLIC_BASE}/parameters", HTTP_IF_NONE_MATCH=etag)
    assert second.status_code == 304
    assert second["ETag"] == etag


def test_public_features_filters_and_hides_deprecated():
    call_command("seed_catalog")
    CatalogFeature.objects.create(
        code="legacy_feature",
        category="legacy",
        status=FeatureStatus.DEPRECATED,
        is_highlighted=False,
        sort_order=999,
        name={"es": "Vieja", "en": "Old"},
        summary={"es": "Resumen", "en": "Summary"},
        description={"es": "Desc", "en": "Desc"},
    )
    client = APIClient()

    res = client.get(f"{PUBLIC_BASE}/features")
    assert res.status_code == 200
    codes = [item["code"] for item in res.json()["items"]]
    assert "habit_tracking" in codes
    assert "legacy_feature" not in codes

    res_hi = client.get(f"{PUBLIC_BASE}/features", {"highlighted": "true", "lang": "en"})
    assert res_hi.status_code == 200
    assert all(item["is_highlighted"] for item in res_hi.json()["items"])
    assert all(isinstance(item["name"], str) for item in res_hi.json()["items"])

    res_cat = client.get(f"{PUBLIC_BASE}/features", {"category": "focus"})
    assert res_cat.status_code == 200
    assert [item["code"] for item in res_cat.json()["items"]] == ["focus_timer"]

    res_dep_detail = client.get(f"{PUBLIC_BASE}/features/legacy_feature")
    assert res_dep_detail.status_code == 404

    res_detail = client.get(f"{PUBLIC_BASE}/features/habit_tracking", {"lang": "es"})
    assert res_detail.status_code == 200
    assert res_detail.json()["code"] == "habit_tracking"


def test_public_plans_only_active_and_currency_filter():
    call_command("seed_catalog")
    CatalogPlan.objects.create(
        code="secret_draft",
        status=PlanStatus.DRAFT,
        name={"es": "Borrador", "en": "Draft"},
        description={"es": "Desc", "en": "Desc"},
        pricing_mode="paid",
        limits=[],
        cta_label={"es": "Pronto", "en": "Soon"},
    )
    client = APIClient()

    res = client.get(f"{PUBLIC_BASE}/plans", {"currency": "COP"})
    assert res.status_code == 200
    items = res.json()["items"]
    assert [p["code"] for p in items] == ["free", "pro"]
    assert all(price["currency"] == "COP" for price in items[0]["prices"])
    assert items[0]["prices"][0]["amount"] == "0.00"
    pro_prices = {price["interval"]: price for price in items[1]["prices"]}
    assert pro_prices["month"]["amount"] == "19900.00"
    assert pro_prices["month"]["launch_amount"] == "12900.00"
    assert pro_prices["year"]["amount"] == "169900.00"
    assert pro_prices["year"]["launch_amount"] == "99900.00"

    assert client.get(f"{PUBLIC_BASE}/plans/secret_draft").status_code == 404
    assert client.get(f"{PUBLIC_BASE}/plans/free").status_code == 200
    assert client.get(f"{PUBLIC_BASE}/plans/pro").status_code == 200
    assert client.get(f"{PUBLIC_BASE}/plans", {"currency": "EUR"}).status_code == 400


def test_public_faqs_filters_and_hides_unpublished():
    call_command("seed_catalog")
    CatalogFaq.objects.create(
        code="internal_draft_faq",
        category="pricing",
        surfaces=["landing"],
        is_published=False,
        sort_order=99,
        question={"es": "Pregunta?", "en": "Question?"},
        answer={"es": "Respuesta", "en": "Answer"},
    )
    client = APIClient()

    res = client.get(f"{PUBLIC_BASE}/faqs", {"surface": "docs", "category": "offline"})
    assert res.status_code == 200
    items = res.json()["items"]
    assert [f["code"] for f in items] == ["works_offline"]
    assert "is_published" not in items[0]

    assert client.get(f"{PUBLIC_BASE}/faqs/internal_draft_faq").status_code == 404
    assert client.get(f"{PUBLIC_BASE}/faqs/works_offline").status_code == 200


def test_public_parameters_returns_settings_values(settings):
    client = APIClient()
    res = client.get(f"{PUBLIC_BASE}/parameters")
    assert res.status_code == 200
    body = res.json()
    assert body["privacy_policy_version"] == int(settings.PRIVACY_POLICY_VERSION)
    assert body["gamification"]["coins_per_minimum"] == settings.COINS_PER_MINIMUM
    assert body["gamification"]["consolidation_periods"] == 30
