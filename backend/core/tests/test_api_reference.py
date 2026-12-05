"""OpenAPI reference (`/api/v1/schema/`, `/docs/`, `/redoc/`): Lúmina W developers only."""

import hashlib
import json
import re
from pathlib import Path

import pytest
import yaml
from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.staticfiles import finders

from accounts.tests.factories import UserFactory
from conftest import PASSWORD, login
from core.services.api_reference import REFERENCE_PATH

pytestmark = pytest.mark.django_db

SCHEMA = "/api/v1/schema/"
DOCS = "/api/v1/docs/"
REDOC = "/api/v1/redoc/"
PAGES = (SCHEMA, DOCS, REDOC)
CONTRACT_DIR = Path(settings.REPO_DIR) / "contract"


@pytest.fixture
def staff(db):
    user = UserFactory(password=PASSWORD, is_staff=True)
    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
    return user


@pytest.fixture
def staff_client(client, staff):
    client.force_login(staff)
    return client


def test_reference_copy_is_byte_identical_to_the_vendored_contract():
    """The image ships `core/reference/openapi.yaml`; `contract/` stays the source."""
    expected = (CONTRACT_DIR / "SHA256SUMS").read_text().split()[0]
    assert hashlib.sha256(REFERENCE_PATH.read_bytes()).hexdigest() == expected
    assert REFERENCE_PATH.read_bytes() == (CONTRACT_DIR / "openapi.yaml").read_bytes()


@pytest.mark.parametrize("url", PAGES)
def test_anonymous_is_rejected(client, url):
    response = client.get(url)
    assert response.status_code == 401
    assert "openapi" not in response.content.decode()


@pytest.mark.parametrize("url", PAGES)
def test_non_staff_user_is_rejected(auth_client, url):
    response = auth_client.get(url)
    assert response.status_code == 403
    assert "openapi" not in response.content.decode()


@pytest.mark.parametrize("url", PAGES)
def test_staff_session_is_served(staff_client, url):
    assert staff_client.get(url).status_code == 200


def test_staff_browser_login_reaches_the_docs(client, staff):
    """The PWA login (allauth headless session) is enough: no admin, no token."""
    assert login(client, staff.email).status_code == 200
    assert client.get(DOCS).status_code == 200


def test_schema_is_the_contract_for_this_environment(staff_client):
    response = staff_client.get(SCHEMA)
    document = yaml.safe_load(response.content)
    contract = yaml.safe_load((CONTRACT_DIR / "openapi.yaml").read_text(encoding="utf-8"))
    assert document["openapi"] == "3.1.0"
    assert document["info"] == contract["info"]
    assert set(document["paths"]) == set(contract["paths"])
    assert document["servers"] == [
        {"url": "http://testserver/api/v1", "description": "This environment"}
    ]
    assert response["Cache-Control"] == "no-store"


def test_schema_as_json_for_swagger_ui(staff_client):
    response = staff_client.get(SCHEMA, HTTP_ACCEPT="application/json")
    assert response["Content-Type"].startswith("application/json")
    assert "paths" in json.loads(response.content)


@pytest.mark.parametrize("accept", ["application/yaml", "application/json"])
def test_no_internal_path_is_published(staff_client, accept):
    body = staff_client.get(SCHEMA, HTTP_ACCEPT=accept).content.decode()
    document = yaml.safe_load(body)
    assert not [p for p in document["paths"] if p.startswith("/internal")]
    assert "/internal/" not in body


def test_internal_paths_are_dropped_even_if_the_contract_gains_one(monkeypatch):
    from core.services import api_reference

    contract = {"openapi": "3.1.0", "paths": {"/me": {}, "/internal/commercial/v1/meta": {}}}
    monkeypatch.setattr(api_reference, "_contract", lambda: contract)
    document = api_reference.build_reference("https://example.test/api/v1")
    assert list(document["paths"]) == ["/me"]
    assert "/internal/commercial/v1/meta" in contract["paths"]


@pytest.mark.parametrize("url", [DOCS, REDOC])
def test_docs_pages_load_nothing_from_a_cdn(staff_client, url):
    html = staff_client.get(url).content.decode()
    if url == DOCS:
        html += staff_client.get(DOCS + "?script=").content.decode()
    remote = re.findall(r"""(?:src|href)=["'](https?:)?//[^"']+""", html)
    assert not remote, remote
    for host in ("cdn.jsdelivr.net", "unpkg.com", "fonts.googleapis.com", "fonts.gstatic.com"):
        assert host not in html
    assets = re.findall(r"""src=["'](/static/[^"']+)["']""", html)
    assert assets
    for asset in assets:
        assert finders.find(asset.removeprefix(settings.STATIC_URL)), asset


def test_swagger_page_has_no_inline_script(staff_client):
    html = staff_client.get(DOCS).content.decode()
    assert "<script>" not in html
    assert 'src="/api/v1/docs/?script="' in html


def test_reference_routes_are_not_in_the_generated_schema():
    from drf_spectacular.generators import SchemaGenerator

    document = SchemaGenerator().get_schema(request=None, public=True)
    assert not {"/schema/", "/docs/", "/redoc/"} & set(document["paths"])
