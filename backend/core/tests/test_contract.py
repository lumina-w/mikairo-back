"""The served API matches the approved contract (contract/openapi.yaml).

docs: contract/README.md. The allauth headless paths are not DRF views and
are excluded on both sides.
"""

import os
from pathlib import Path

import pytest
import yaml
from django.conf import settings
from drf_spectacular.generators import SchemaGenerator

from core.contract import describe, diff, operations

CONTRACT_PATH = Path(settings.REPO_DIR) / "contract" / "openapi.yaml"
EXCLUDED_PREFIXES = ("/auth/browser/", "/auth/accounts/")


def _excluded(path: str, op: dict) -> bool:
    return path.startswith(EXCLUDED_PREFIXES) or op.get("x-served-by") == "django-allauth-headless"


@pytest.fixture(scope="module")
def contract():
    doc = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
    ops = {k: v for k, v in operations(doc).items() if not _excluded(k[1], v)}
    return doc, ops


@pytest.fixture(scope="module")
def generated():
    doc = SchemaGenerator().get_schema(request=None, public=True)
    ops = {k: v for k, v in operations(doc).items() if not _excluded(k[1], v)}
    return doc, ops


def test_contract_file_matches_its_checksum():
    import hashlib

    expected = (CONTRACT_PATH.parent / "SHA256SUMS").read_text().split()[0]
    assert hashlib.sha256(CONTRACT_PATH.read_bytes()).hexdigest() == expected


def test_every_served_operation_is_in_the_contract(generated, contract):
    extra = sorted(set(generated[1]) - set(contract[1]))
    assert not extra, f"Operations served but not in the contract: {extra}"


def test_served_operations_match_the_contract(generated, contract):
    gen_doc, gen_ops = generated
    con_doc, con_ops = contract
    problems = []
    for key in sorted(set(gen_ops) & set(con_ops)):
        mine = describe(gen_ops[key], gen_doc, gen_doc.get("security"))
        theirs = describe(con_ops[key], con_doc, con_doc.get("security"))
        problems += [f"{key[0].upper()} {key[1]}{line}" for line in diff(mine, theirs)]
    assert not problems, "\n".join(problems)


def test_pending_operations(generated, contract):
    pending = sorted(set(contract[1]) - set(generated[1]))
    if os.environ.get("CONTRACT_REQUIRE_COMPLETE") == "1":
        assert not pending, f"Contract operations not implemented: {pending}"
    elif pending:
        pytest.skip(f"{len(pending)} contract operations pending implementation")


def _doc(props, required):
    schema = {"type": "object", "properties": props, "required": required}
    return {
        "paths": {
            "/x": {
                "get": {
                    "operationId": "x",
                    "responses": {"200": {"content": {"application/json": {"schema": schema}}}},
                }
            }
        }
    }


def test_comparator_detects_shape_changes():
    contract_doc = _doc({"a": {"type": "string"}, "b": {"type": ["integer", "null"]}}, ["a", "b"])
    cases = {
        "missing property": _doc({"a": {"type": "string"}}, ["a"]),
        "lost nullability": _doc({"a": {"type": "string"}, "b": {"type": "integer"}}, ["a", "b"]),
        "type change": _doc(
            {"a": {"type": "boolean"}, "b": {"type": ["integer", "null"]}}, ["a", "b"]
        ),
        "required change": _doc(
            {"a": {"type": "string"}, "b": {"type": ["integer", "null"]}}, ["a"]
        ),
    }
    theirs = describe(operations(contract_doc)[("get", "/x")], contract_doc, None)
    for name, generated_doc in cases.items():
        mine = describe(operations(generated_doc)[("get", "/x")], generated_doc, None)
        assert diff(mine, theirs), name
    same = describe(operations(contract_doc)[("get", "/x")], contract_doc, None)
    assert diff(same, theirs) == []
