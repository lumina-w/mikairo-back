"""Structural comparison of an OpenAPI document with the approved contract.

Used by `core/tests/test_contract.py`. Two operations match when they have
the same operationId, the same public or authenticated security, the same
path, query and header parameters (name, location, required), the same
request body and the same 2xx responses. Schemas are compared by shape:
properties, required fields, types, enum values, array items and
nullability. Descriptions, examples, formats, bounds and extensions are
ignored on purpose: they are documentation, not shape.
"""

from typing import Any

HTTP_METHODS = ("get", "post", "put", "patch", "delete")
IGNORED_PARAMETERS = {("Accept-Language", "header")}


def _resolve(node: Any, doc: dict[str, Any]) -> Any:
    seen = 0
    while isinstance(node, dict) and "$ref" in node:
        parts = node["$ref"].lstrip("#/").split("/")
        target: Any = doc
        for part in parts:
            target = target[part]
        node = target
        seen += 1
        if seen > 50:
            raise ValueError("reference loop")
    return node


def _is_null(node: Any) -> bool:
    return isinstance(node, dict) and (
        node.get("type") == "null" or node.get("enum") in ([None], [None, ""])
    )


def shape(schema: Any, doc: dict[str, Any], depth: int = 0) -> Any:
    if depth > 30:
        return "..."
    schema = _resolve(schema, doc)
    if not isinstance(schema, dict):
        return schema
    nullable = False
    for key in ("oneOf", "anyOf"):
        if key in schema:
            options = [_resolve(o, doc) for o in schema[key]]
            real = [o for o in options if not _is_null(o)]
            # drf-spectacular adds BlankEnum ("") next to nullable choices.
            real = [o for o in real if o.get("enum") != [""]]
            nullable = len(real) != len(options) or nullable
            if len(real) == 1:
                inner = shape(real[0], doc, depth + 1)
                if isinstance(inner, dict):
                    inner = {**inner, "nullable": inner.get("nullable", False) or nullable}
                return inner
            return {
                "oneOf": sorted(repr(shape(o, doc, depth + 1)) for o in real),
                "nullable": nullable,
            }
    if "allOf" in schema and len(schema["allOf"]) == 1:
        return shape(schema["allOf"][0], doc, depth + 1)
    types = schema.get("type")
    if isinstance(types, list):
        nullable = "null" in types
        rest = [t for t in types if t != "null"]
        types = rest[0] if len(rest) == 1 else tuple(rest)
    if schema.get("nullable"):
        nullable = True
    out: dict[str, Any] = {"nullable": nullable}
    if "enum" in schema:
        values = [v for v in schema["enum"] if v not in (None, "")]
        out["enum"] = sorted(values, key=str)
        out["type"] = types or ("integer" if all(isinstance(v, int) for v in values) else "string")
        return out
    if types == "object" or "properties" in schema:
        out["type"] = "object"
        props = schema.get("properties", {})
        out["properties"] = {
            name: shape(value, doc, depth + 1) for name, value in sorted(props.items())
        }
        out["required"] = sorted(schema.get("required", []))
        return out
    if types == "array":
        out["type"] = "array"
        out["items"] = shape(schema.get("items", {}), doc, depth + 1)
        return out
    if types in ("number", "integer"):
        out["type"] = "number"  # Decimal fields may render as either
        return out
    out["type"] = types or "any"
    return out


def operations(doc: dict[str, Any], prefix: str = "") -> dict[tuple[str, str], dict[str, Any]]:
    ops = {}
    for path, item in doc.get("paths", {}).items():
        shared = item.get("parameters", [])
        for method in HTTP_METHODS:
            if method in item:
                op = dict(item[method])
                op["parameters"] = shared + op.get("parameters", [])
                ops[(method, path.removeprefix(prefix))] = op
    return ops


def describe(op: dict[str, Any], doc: dict[str, Any], default_security: Any) -> dict[str, Any]:
    params = set()
    for raw in op.get("parameters", []):
        param = _resolve(raw, doc)
        key = (param["name"], param["in"])
        if key not in IGNORED_PARAMETERS:
            params.add((param["name"], param["in"], bool(param.get("required", False))))
    body = {}
    for ctype, media in op.get("requestBody", {}).get("content", {}).items():
        body[ctype] = shape(media.get("schema", {}), doc)
    responses = {}
    for status, raw in op.get("responses", {}).items():
        if not str(status).startswith("2"):
            continue
        response = _resolve(raw, doc)
        content = response.get("content", {})
        responses[str(status)] = {
            ctype: shape(m.get("schema", {}), doc) for ctype, m in content.items()
        }
    security = op.get("security", default_security)
    return {
        "operationId": op.get("operationId"),
        "public": security in (None, [], [{}]),
        "parameters": sorted(params),
        "requestBody": body,
        "responses": responses,
    }


def diff(a: Any, b: Any, path: str = "") -> list[str]:
    """Human-readable differences between two shapes (a = generated, b = contract)."""
    if type(a) is not type(b):
        return [f"{path}: generated {a!r} != contract {b!r}"]
    if isinstance(a, dict):
        out = []
        for key in sorted(set(a) | set(b), key=str):
            if key not in a:
                out.append(f"{path}.{key}: missing in generated schema")
            elif key not in b:
                out.append(f"{path}.{key}: not in the contract")
            else:
                out.extend(diff(a[key], b[key], f"{path}.{key}"))
        return out
    if a != b:
        return [f"{path}: generated {a!r} != contract {b!r}"]
    return []
