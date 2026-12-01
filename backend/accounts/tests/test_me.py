"""GET, PATCH and DELETE /me."""

from datetime import timedelta

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

from accounts.models import User
from accounts.services.deletion import purge_due_accounts
from conftest import AUTH, PASSWORD, login
from core.models import AuditAction, AuditLog

pytestmark = pytest.mark.django_db

USER_FIELDS = {
    "id",
    "email",
    "display_name",
    "locale",
    "timezone",
    "week_start_day",
    "theme",
    "email_verified",
    "has_password",
    "sensitive_data_consent",
    "onboarding_completed_at",
    "notify_focus_phase_end",
    "notify_weekly_report",
    "created_at",
    "updated_at",
}


class TestGetMe:
    def test_requires_a_session(self, api_client):
        response = api_client.get("/api/v1/me")
        assert response.status_code == 401
        assert response["Content-Type"] == "application/problem+json"
        assert response.json()["code"] == "authentication_required"

    def test_returns_the_contract_fields_and_no_store(self, auth_client, user):
        response = auth_client.get("/api/v1/me")
        assert response.status_code == 200
        assert set(response.json()) == USER_FIELDS
        assert response.json()["email"] == user.email
        assert response["Cache-Control"] == "no-store"


class TestPatchMe:
    def test_updates_preferences(self, auth_client, user):
        response = auth_client.patch(
            "/api/v1/me",
            {
                "timezone": "Europe/Madrid",
                "week_start_day": 6,
                "theme": "dark",
                "sensitive_data_consent": False,
            },
        )
        assert response.status_code == 200
        user.refresh_from_db()
        assert (user.timezone, user.week_start_day, user.theme) == ("Europe/Madrid", 6, "dark")
        assert user.sensitive_data_consent_at is None

    def test_granting_sensitive_data_consent_records_the_time(self, auth_client, user):
        user.sensitive_data_consent_at = None
        user.save()
        response = auth_client.patch("/api/v1/me", {"sensitive_data_consent": True})
        assert response.json()["sensitive_data_consent"] is True
        user.refresh_from_db()
        assert user.sensitive_data_consent_at is not None

    def test_signup_without_locale_uses_the_request_language(self, client):
        from conftest import AUTH, PASSWORD

        client.post(
            f"{AUTH}/auth/signup",
            {
                "email": "sin@example.com",
                "password": PASSWORD,
                "privacy_policy_version": "1",
                "accept_privacy_policy": True,
            },
            content_type="application/json",
            HTTP_ACCEPT_LANGUAGE="en",
        )
        created = User.objects.get(email="sin@example.com")
        assert (created.locale, created.timezone, created.sensitive_data_consent_at) == (
            "en",
            "UTC",
            None,
        )

    def test_email_and_server_fields_are_not_writable(self, auth_client, user):
        response = auth_client.patch(
            "/api/v1/me", {"email": "x@example.com", "is_staff": True, "coin_balance": 9}
        )
        assert response.status_code == 200
        user.refresh_from_db()
        assert user.email != "x@example.com" and not user.is_staff and user.coin_balance == 0

    @pytest.mark.parametrize(
        ("payload", "field"),
        [
            ({"timezone": "Mars/Olympus"}, "timezone"),
            ({"week_start_day": 7}, "week_start_day"),
            ({"locale": "fr"}, "locale"),
            ({"theme": "pink"}, "theme"),
            ({"display_name": ""}, "display_name"),
            ({"display_name": "x" * 81}, "display_name"),
        ],
    )
    def test_invalid_values_answer_field_errors(self, auth_client, payload, field):
        response = auth_client.patch("/api/v1/me", payload)
        assert response.status_code == 400
        body = response.json()
        assert body["code"] == "validation_error"
        assert field in body["errors"]
        assert {"code", "message"} <= set(body["errors"][field][0])

    def test_stale_updated_at_answers_409_with_current(self, auth_client, user):
        old = (user.updated_at - timedelta(minutes=5)).isoformat()
        response = auth_client.patch("/api/v1/me", {"theme": "dark", "updated_at": old})
        assert response.status_code == 409
        assert response.json()["code"] == "stale_update"
        assert response.json()["current"]["id"] == str(user.id)

    def test_stale_if_unmodified_since_answers_409(self, auth_client):
        response = auth_client.patch(
            "/api/v1/me",
            {"theme": "dark"},
            HTTP_IF_UNMODIFIED_SINCE="Mon, 01 Jan 2024 00:00:00 GMT",
        )
        assert response.status_code == 409

    def test_errors_are_translated_with_the_account_locale(self, auth_client, user):
        user.locale = "es"
        user.save()
        response = auth_client.patch("/api/v1/me", {"timezone": "Mars/Olympus"})
        assert response.json()["title"] == "Error de validación"
        assert response.json()["errors"]["timezone"][0]["message"] == "Zona horaria desconocida."


def _reauthenticated_client(user) -> Client:
    client = Client()
    login(client, user.email)
    client.post(
        f"{AUTH}/auth/reauthenticate", {"password": PASSWORD}, content_type="application/json"
    )
    return client


class TestDeleteMe:
    def test_requires_recent_reauthentication(self, user):
        client = Client()
        login(client, user.email)
        response = client.delete(
            "/api/v1/me", {"confirm_email": user.email}, content_type="application/json"
        )
        assert response.status_code == 401
        assert response.json()["code"] == "reauthentication_required"

    def test_requires_the_typed_email(self, user):
        client = _reauthenticated_client(user)
        response = client.delete(
            "/api/v1/me", {"confirm_email": "other@example.com"}, content_type="application/json"
        )
        assert response.status_code == 400
        assert response.json()["code"] == "confirmation_mismatch"

    def test_deletes_ends_sessions_and_schedules_the_purge(self, user):
        other_device = Client()
        login(other_device, user.email)
        client = _reauthenticated_client(user)
        response = client.delete(
            "/api/v1/me", {"confirm_email": user.email.upper()}, content_type="application/json"
        )
        assert response.status_code == 202
        user.refresh_from_db()
        assert user.deleted_at is not None and not user.is_active
        assert user.purge_after - user.deleted_at == timedelta(days=7)
        assert client.get("/api/v1/me").status_code == 401
        assert other_device.get("/api/v1/me").status_code == 401
        assert login(Client(), user.email).status_code != 200
        assert AuditLog.objects.filter(user=user, action=AuditAction.ACCOUNT_DELETE).exists()
        assert "deleted" in mail.outbox[-1].subject.lower()

    def test_purge_removes_the_account_and_keeps_anonymized_audit(self, user):
        client = _reauthenticated_client(user)
        client.delete("/api/v1/me", {"confirm_email": user.email}, content_type="application/json")
        assert purge_due_accounts() == 0  # grace period not over
        assert purge_due_accounts(now=timezone.now() + timedelta(days=8)) == 1
        assert not User.objects.filter(id=user.id).exists()
        audit = AuditLog.objects.filter(action=AuditAction.ACCOUNT_DELETE).get()
        assert audit.user_id is None and audit.user_ref


class TestOnboardingAndAlerts:
    def test_new_accounts_start_without_onboarding_and_with_alerts_on(self, auth_client):
        body = auth_client.get("/api/v1/me").json()
        assert body["onboarding_completed_at"] is None
        assert body["notify_focus_phase_end"] is True and body["notify_weekly_report"] is True

    def test_onboarding_completed_is_idempotent_and_can_be_cleared(self, auth_client, user):
        first = auth_client.patch("/api/v1/me", {"onboarding_completed": True}, format="json")
        stamp = first.json()["onboarding_completed_at"]
        assert first.status_code == 200 and stamp is not None
        again = auth_client.patch("/api/v1/me", {"onboarding_completed": True}, format="json")
        assert again.json()["onboarding_completed_at"] == stamp
        cleared = auth_client.patch("/api/v1/me", {"onboarding_completed": False}, format="json")
        assert cleared.json()["onboarding_completed_at"] is None
        user.refresh_from_db()
        assert user.onboarding_completed_at is None

    def test_onboarding_completed_at_is_read_only(self, auth_client, user):
        auth_client.patch(
            "/api/v1/me", {"onboarding_completed_at": "2020-01-01T00:00:00Z"}, format="json"
        )
        user.refresh_from_db()
        assert user.onboarding_completed_at is None

    def test_alert_preferences_are_stored(self, auth_client, user):
        response = auth_client.patch(
            "/api/v1/me",
            {"notify_focus_phase_end": False, "notify_weekly_report": False},
            format="json",
        )
        body = response.json()
        assert (body["notify_focus_phase_end"], body["notify_weekly_report"]) == (False, False)
        user.refresh_from_db()
        assert not user.notify_focus_phase_end and not user.notify_weekly_report

    def test_invalid_preference_answers_a_field_error(self, auth_client):
        response = auth_client.patch("/api/v1/me", {"notify_weekly_report": "maybe"}, format="json")
        assert response.status_code == 400
        assert "notify_weekly_report" in response.json()["errors"]

    def test_migration_marks_existing_accounts_as_onboarded(self, user):
        import importlib

        from django.apps import apps

        module = importlib.import_module(
            "accounts.migrations.0002_add_onboarding_and_alert_preferences"
        )
        module.mark_existing_users_onboarded(apps, None)
        user.refresh_from_db()
        assert user.onboarding_completed_at == user.created_at

    def test_export_profile_carries_the_new_fields(self, user):
        from accounts.services.export import export_profile

        row = export_profile(user)[0]
        assert {"onboarding_completed_at", "notify_focus_phase_end", "notify_weekly_report"} <= set(
            row
        )
