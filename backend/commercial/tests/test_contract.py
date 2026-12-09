"""The internal API answers exactly the shapes of the vendored contract (SR-28).

docs: contract/internal-commercial/README.md.
"""

import hashlib
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from django.conf import settings
from django.utils import timezone
from drf_spectacular.generators import SchemaGenerator

from accounts.services.deletion import purge_due_accounts
from accounts.tests.factories import UserFactory
from commercial.services.activity import snapshot_day

CONTRACT_DIR = Path(settings.REPO_DIR) / "contract" / "internal-commercial" / "v1"

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def contract() -> dict[str, Any]:
    return yaml.safe_load((CONTRACT_DIR / "openapi.yaml").read_text(encoding="utf-8"))


def schema(doc: dict[str, Any], name: str) -> dict[str, Any]:
    return doc["components"]["schemas"][name]


def resolve(doc: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    while "$ref" in node:
        node = schema(doc, node["$ref"].rsplit("/", 1)[-1])
    return node


def assert_matches(doc: dict[str, Any], node: dict[str, Any], value: Any, where: str) -> None:
    """Exact key sets (no extra field, every required one) at every object level."""
    node = resolve(doc, node)
    for key in ("oneOf", "anyOf"):
        if key in node:
            options = [resolve(doc, o) for o in node[key]]
            if value is None:
                assert any(o.get("type") == "null" for o in options), where
                return
            real = [o for o in options if o.get("type") != "null"]
            assert_matches(doc, real[0], value, where)
            return
    kind = node.get("type")
    if isinstance(kind, list) and value is None:
        assert "null" in kind, where
        return
    if node.get("properties") is not None and isinstance(value, dict):
        props = node["properties"]
        assert set(value) <= set(props), f"{where}: extra {set(value) - set(props)}"
        assert set(node.get("required", [])) <= set(value), f"{where}: missing required"
        for name, item in value.items():
            assert_matches(doc, props[name], item, f"{where}.{name}")
    elif kind == "array" or (isinstance(kind, list) and "array" in kind):
        for i, item in enumerate(value):
            assert_matches(doc, node["items"], item, f"{where}[{i}]")
    if "enum" in node and value is not None:
        assert value in node["enum"], f"{where}: {value!r} not in enum"


def page_schema(doc: dict[str, Any], path: str) -> dict[str, Any]:
    return doc["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]


def test_contract_file_matches_its_checksum():
    expected = (CONTRACT_DIR / "SHA256SUMS").read_text().split()[0]
    actual = hashlib.sha256((CONTRACT_DIR / "openapi.yaml").read_bytes()).hexdigest()
    assert actual == expected


def test_internal_paths_are_not_in_the_public_schema():
    generated = SchemaGenerator().get_schema(request=None, public=True)
    assert not [p for p in generated["paths"] if "internal" in p or "commercial" in p]


def test_responses_match_the_contract(contract, service):
    live = UserFactory()
    gone = UserFactory()
    gone.deleted_at = timezone.now()
    gone.purge_after = timezone.now() - timedelta(seconds=1)
    gone.is_active = False
    gone.save()
    purge_due_accounts()
    snapshot_day()

    checks = [
        ("/meta", {}, page_schema(contract, "/meta")),
        ("/health", {}, page_schema(contract, "/health")),
        ("/profile", {}, page_schema(contract, "/profile")),
        ("/accounts", {"include_deleted": "true"}, page_schema(contract, "/accounts")),
        (f"/accounts/{live.pk}", {}, page_schema(contract, "/accounts/{account_id}")),
        (f"/accounts/{gone.pk}", {}, page_schema(contract, "/accounts/{account_id}")),
        ("/events", {}, page_schema(contract, "/events")),
        (
            "/activity/daily",
            {"from": "2026-01-01", "to": "2026-03-31"},
            page_schema(contract, "/activity/daily"),
        ),
        ("/plans", {}, page_schema(contract, "/plans")),
        ("/subscriptions", {}, page_schema(contract, "/subscriptions")),
        ("/payments", {}, page_schema(contract, "/payments")),
    ]
    for path, params, node in checks:
        response = service(path, **params)
        assert response.status_code == 200, path
        assert_matches(contract, node, response.json(), path)


def test_problems_match_the_contract(contract, service, make_token, monkeypatch):
    """IPI-TEST-04: error bodies are valid `Problem` objects, `request_id` included."""
    from rest_framework.test import APIClient

    from commercial.tests.conftest import BASE

    bodies = {
        "not_found": service("/no-such-resource"),
        "invalid_parameter": service("/accounts", limit=0),
        "invalid_cursor": service("/events", after="x"),
        "insufficient_scope": service("/accounts", token=make_token(scope="")),
        "token_expired": service("/meta", token=make_token(exp=1, iat=0)),
        "unauthenticated": APIClient().get(f"{BASE}/meta"),
    }
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token()}")
    bodies["method_not_allowed"] = client.delete(f"{BASE}/meta")

    def boom(*args, **kwargs):
        raise RuntimeError

    monkeypatch.setattr("commercial.views.committed_watermark", boom)
    bodies["internal_error"] = service("/health")
    for code, response in bodies.items():
        assert response["Content-Type"] == "application/problem+json", code
        body = response.json()
        assert body["code"] == code and body["request_id"], code
        assert_matches(contract, schema(contract, "Problem"), body, f"problem {code}")


def test_event_data_is_an_account_snapshot(contract, service):
    UserFactory()
    event = service("/events").json()["data"][0]
    data = dict(event["data"])
    data.pop("previous", None)
    data.pop("synthetic", None)
    assert_matches(contract, schema(contract, "Account"), data, "event.data")
