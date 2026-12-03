"""RFC 9457 problem details and status codes (docs/api/README.md)."""

import pytest
from rest_framework.exceptions import ErrorDetail

from core.exceptions import _flatten

pytestmark = pytest.mark.django_db


def test_unknown_path_is_a_problem(api_client):
    response = api_client.get("/api/v1/does-not-exist", HTTP_ACCEPT_LANGUAGE="en")
    assert response.status_code == 404
    assert response["Content-Type"] == "application/problem+json"
    body = response.json()
    assert body == {
        "type": "https://mikairo.co/problems/not_found",
        "title": "Not found",
        "status": 404,
        "code": "not_found",
        "instance": "/api/v1/does-not-exist",
    }


def test_anonymous_request_answers_401(api_client):
    response = api_client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["code"] == "authentication_required"
    assert response.json()["instance"] == "/api/v1/me"


def test_method_not_allowed(auth_client):
    response = auth_client.put("/api/v1/me", {})
    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"
    assert "Allow" in response


def test_malformed_json_is_a_validation_problem(auth_client):
    response = auth_client.patch("/api/v1/me", "{not json", content_type="application/json")
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert response.json()["errors"]["non_field_errors"][0]["code"] == "parse_error"


def test_anonymous_titles_follow_accept_language(api_client):
    response = api_client.get("/api/v1/me", HTTP_ACCEPT_LANGUAGE="es")
    assert response.json()["title"] == "Debes iniciar sesión"
    response = api_client.get("/api/v1/me", HTTP_ACCEPT_LANGUAGE="en")
    assert response.json()["title"] == "Authentication required"


def test_flatten_nested_errors():
    detail = {
        "title": [ErrorDetail("Required.", code="required")],
        "reminders": [{}, {"local_time": [ErrorDetail("Bad.", code="invalid")]}],
    }
    assert _flatten(detail) == {
        "title": [{"code": "required", "message": "Required."}],
        "reminders.1.local_time": [{"code": "invalid", "message": "Bad."}],
    }


def test_no_stack_trace_on_server_error(auth_client, monkeypatch):
    from accounts import views

    def boom(*args, **kwargs):
        raise RuntimeError("secret internals")

    monkeypatch.setattr(views.UserSerializer, "to_representation", boom)
    response = auth_client.get("/api/v1/me")
    assert response.status_code == 500
    assert response.json()["code"] == "server_error"
    assert "secret" not in response.content.decode()
