"""Commercial product profile of `/internal/commercial/v1/profile` (contract 1.1.0).

Every value comes from the deployment environment (`PRODUCT_PROFILE_*` and
`APP_NAME`, listed in `docs/environment.md`). An unset value is served as
`null` or an empty list; this module never supplies a product value itself.
Misconfiguration raises `ProfileConfigurationError`, surfaced by the
`commercial.E001` system check and as `503 unavailable` by the view.
"""

import json
from datetime import date
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.utils import timezone
from django.utils.dateparse import parse_date

COMMERCIAL_STATUSES = ("internal", "beta", "presale", "live", "paused", "discontinued")
LINK_KINDS = (
    "repository",
    "documentation",
    "design",
    "dashboard",
    "monitoring",
    "status",
    "support",
    "legal",
    "marketing",
    "other",
)
ENVIRONMENT_NAMES = ("prod", "stg", "dev", "local")
URL_KINDS = ("app_url", "docs_url", "api_url")
MAX_ITEMS = 100
TRUE_VALUES = ("true", "1", "yes")
FALSE_VALUES = ("false", "0", "no")

_validate_url = URLValidator(schemes=["http", "https"])


class ProfileConfigurationError(ValueError):
    """A `PRODUCT_PROFILE_*` variable holds a value the contract cannot carry."""


def product_slug() -> str:
    """Contract `product` identifier, the first part of the `<product>:<env>` audience."""
    return str(settings.INTERNAL_COMMERCIAL_AUDIENCE).split(":", 1)[0]


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _text(value: Any, name: str, max_length: int) -> str | None:
    if _blank(value):
        return None
    if not isinstance(value, str):
        raise ProfileConfigurationError(f"{name} must be text.")
    value = value.strip()
    if len(value) > max_length:
        raise ProfileConfigurationError(f"{name} is longer than {max_length} characters.")
    return value


def _url(value: Any, name: str) -> str | None:
    text = _text(value, name, 2000)
    if text is None:
        return None
    try:
        _validate_url(text)
    except ValidationError as exc:
        raise ProfileConfigurationError(f"{name} is not an http(s) URL.") from exc
    return text


def _choice(value: Any, name: str, choices: tuple[str, ...]) -> str | None:
    text = _text(value, name, 40)
    if text is not None and text not in choices:
        raise ProfileConfigurationError(f"{name} must be one of {', '.join(choices)}.")
    return text


def _boolean(value: Any, name: str) -> bool | None:
    if isinstance(value, bool):
        return value
    text = _text(value, name, 10)
    if text is None:
        return None
    if text.lower() in TRUE_VALUES:
        return True
    if text.lower() in FALSE_VALUES:
        return False
    raise ProfileConfigurationError(f"{name} must be true or false.")


def _date(value: Any, name: str) -> str | None:
    text = _text(value, name, 10)
    if text is None:
        return None
    try:
        parsed: date | None = parse_date(text)
    except ValueError:
        parsed = None
    if parsed is None:
        raise ProfileConfigurationError(f"{name} must be a YYYY-MM-DD date.")
    return parsed.isoformat()


def _json_list(value: Any, name: str) -> list[dict[str, Any]]:
    if _blank(value):
        return []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ProfileConfigurationError(f"{name} is not valid JSON.") from exc
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ProfileConfigurationError(f"{name} must be a JSON array of objects.")
    if len(value) > MAX_ITEMS:
        raise ProfileConfigurationError(f"{name} has more than {MAX_ITEMS} items.")
    return value


def _only_keys(item: dict[str, Any], allowed: set[str], where: str) -> None:
    extra = set(item) - allowed
    if extra:
        raise ProfileConfigurationError(f"{where} has unknown keys: {', '.join(sorted(extra))}.")


def _clients() -> list[dict[str, Any]]:
    rows = []
    for i, item in enumerate(
        _json_list(settings.PRODUCT_PROFILE_CLIENTS, "PRODUCT_PROFILE_CLIENTS")
    ):
        where = f"PRODUCT_PROFILE_CLIENTS[{i}]"
        _only_keys(item, {"name", "url", "segment"}, where)
        name = _text(item.get("name"), f"{where}.name", 160)
        if name is None:
            raise ProfileConfigurationError(f"{where}.name is required.")
        rows.append(
            {
                "name": name,
                "url": _url(item.get("url"), f"{where}.url"),
                "segment": _text(item.get("segment"), f"{where}.segment", 80),
            }
        )
    return rows


def _links() -> list[dict[str, Any]]:
    rows = []
    for i, item in enumerate(_json_list(settings.PRODUCT_PROFILE_LINKS, "PRODUCT_PROFILE_LINKS")):
        where = f"PRODUCT_PROFILE_LINKS[{i}]"
        _only_keys(item, {"kind", "label", "url"}, where)
        kind = _choice(item.get("kind"), f"{where}.kind", LINK_KINDS)
        label = _text(item.get("label"), f"{where}.label", 120)
        url = _url(item.get("url"), f"{where}.url")
        if kind is None or label is None or url is None:
            raise ProfileConfigurationError(f"{where} needs kind, label and url.")
        rows.append({"kind": kind, "label": label, "url": url})
    return rows


def _environments() -> list[dict[str, Any]]:
    configured = settings.PRODUCT_PROFILE_ENVIRONMENTS
    rows = []
    for name in ENVIRONMENT_NAMES:
        urls = {
            kind: _url(
                configured.get(name, {}).get(kind),
                f"PRODUCT_PROFILE_{name.upper()}_{kind.upper()}",
            )
            for kind in URL_KINDS
        }
        if any(urls.values()):
            rows.append({"name": name, **urls})
    return rows


def build_profile() -> dict[str, Any]:
    """The `ProductProfile` body; raises `ProfileConfigurationError` when misconfigured."""
    return {
        "product": product_slug(),
        "display_name": _text(settings.APP_NAME, "APP_NAME", 120),
        "summary": _text(settings.PRODUCT_PROFILE_SUMMARY, "PRODUCT_PROFILE_SUMMARY", 1000),
        "value_proposition": _text(
            settings.PRODUCT_PROFILE_VALUE_PROPOSITION, "PRODUCT_PROFILE_VALUE_PROPOSITION", 2000
        ),
        "commercial_status": _choice(
            settings.PRODUCT_PROFILE_COMMERCIAL_STATUS,
            "PRODUCT_PROFILE_COMMERCIAL_STATUS",
            COMMERCIAL_STATUSES,
        ),
        "in_production": _boolean(
            settings.PRODUCT_PROFILE_IN_PRODUCTION, "PRODUCT_PROFILE_IN_PRODUCTION"
        ),
        "launched_on": _date(settings.PRODUCT_PROFILE_LAUNCHED_ON, "PRODUCT_PROFILE_LAUNCHED_ON"),
        "environments": _environments(),
        "clients": _clients(),
        "links": _links(),
        "generated_at": timezone.now().isoformat().replace("+00:00", "Z"),
    }


def profile_errors() -> list[str]:
    try:
        build_profile()
    except ProfileConfigurationError as exc:
        return [str(exc)]
    return []
