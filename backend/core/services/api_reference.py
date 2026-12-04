"""The OpenAPI reference served to Lúmina W developers (`/api/v1/schema/`).

The served document is the approved contract, not the drf-spectacular output:
it is the complete reference (it also documents the django-allauth headless
endpoints, which are not DRF views). The image is built from `backend/`, so
`contract/openapi.yaml` is not in it; `core/reference/openapi.yaml` is a
byte-identical copy that `core/tests/test_api_reference.py` keeps in step.
"""

import copy
from functools import cache
from pathlib import Path
from typing import Any

import yaml

REFERENCE_PATH = Path(__file__).resolve().parent.parent / "reference" / "openapi.yaml"
INTERNAL_PREFIX = "/internal/"


@cache
def _contract() -> dict[str, Any]:
    document: dict[str, Any] = yaml.safe_load(REFERENCE_PATH.read_text(encoding="utf-8"))
    return document


def build_reference(api_base_url: str) -> dict[str, Any]:
    """The contract with this environment as its only server and no internal path.

    The contract lists every environment's server, so Swagger UI "Try it out"
    from staging would call production; one server pointing at the current
    host keeps requests in the environment that served the page.
    """
    document = copy.deepcopy(_contract())
    document["servers"] = [{"url": api_base_url, "description": "This environment"}]
    document["paths"] = {
        path: item
        for path, item in document.get("paths", {}).items()
        if not path.startswith(INTERNAL_PREFIX)
    }
    return document
