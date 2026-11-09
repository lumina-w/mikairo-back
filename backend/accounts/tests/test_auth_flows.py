"""Authentication through django-allauth headless (browser client)."""

from urllib.parse import parse_qs, urlsplit

import pytest
from allauth.account.models import EmailAddress
from django.core import mail
from django.test import Client

from accounts.models import User
from conftest import AUTH, PASSWORD, email_key, login
from core.models import AuditAction, AuditLog

pytestmark = pytest.mark.django_db

SIGNUP = {
    "email": "Nueva@Example.com",
    "password": PASSWORD,
    "display_name": "Nueva",
    "locale": "es",
    "timezone": "America/Bogota",
    "privacy_policy_version": "1",
    "accept_privacy_policy": True,
    "sensitive_data_consent": True,
}


def signup(client, HTTP_ACCEPT_LANGUAGE="es", **overrides):
    return client.post(
        f"{AUTH}/auth/signup",
        {**SIGNUP, **overrides},
        content_type="application/json",
        HTTP_ACCEPT_LANGUAGE=HTTP_ACCEPT_LANGUAGE,
    )


class TestSignup:
    def test_signup_stores_profile_consent_and_requires_verification(self, client):
        response = signup(client)
        assert response.status_code == 401
        flows = {f["id"]: f for f in response.json()["data"]["flows"]}
        assert flows["verify_email"]["is_pending"] is True

        user = User.objects.get()
        assert user.email == "nueva@example.com"
        assert (user.display_name, user.locale, user.timezone) == ("Nueva", "es", "America/Bogota")
        assert user.privacy_policy_version == "1"
        assert user.privacy_accepted_at is not None
        assert user.sensitive_data_consent_at is not None
        assert user.email_verified is False
        assert user.check_password(PASSWORD)
        assert user.password.startswith("md5$")  # test hasher; production uses Argon2

    def test_verification_email_is_in_the_user_locale(self, client):
        signup(client)
        assert len(mail.outbox) == 1
        message = mail.outbox[0]
        assert message.subject.startswith("[TestApp] ")
        assert "http://app.testserver/account/verify-email/" in message.body
        assert "TestApp" in message.body and "testserver!" not in message.body

    def test_emails_follow_the_account_locale_not_the_request(self, client):
        signup(client, locale="en", HTTP_ACCEPT_LANGUAGE="es")
        assert "Hello from TestApp" in mail.outbox[-1].body

    def test_signup_without_privacy_acceptance_is_refused(self, client):
        response = signup(client, accept_privacy_policy=False)
        assert response.status_code == 400
        assert {e["param"] for e in response.json()["errors"]} == {"accept_privacy_policy"}
        assert not User.objects.exists()

    def test_signup_with_outdated_policy_version_is_refused(self, client):
        response = signup(client, privacy_policy_version="0")
        assert response.status_code == 400
        assert response.json()["errors"][0]["code"] == "outdated_privacy_policy"

    def test_signup_with_invalid_timezone_is_refused(self, client):
        response = signup(client, timezone="Mars/Olympus")
        assert response.status_code == 400
        assert response.json()["errors"][0]["param"] == "timezone"

    def test_short_password_is_refused(self, client):
        response = signup(client, password="short")
        assert response.status_code == 400

    def test_existing_email_answers_like_a_new_one(self, client, user):
        response = signup(client, email=user.email.upper())
        assert response.status_code == 401
        assert User.objects.filter(email=user.email).count() == 1


class TestVerificationAndLogin:
    def test_unverified_account_cannot_log_in(self, client):
        signup(client)
        other = Client()
        response = login(other, "nueva@example.com")
        assert response.status_code == 401
        pending = [f["id"] for f in response.json()["data"]["flows"] if f.get("is_pending")]
        assert pending == ["verify_email"]
        assert other.get("/api/v1/me").status_code == 401

    def test_verifying_the_email_signs_in_and_marks_verified(self, client):
        signup(client)
        key = email_key("/account/verify-email/")
        response = client.post(
            f"{AUTH}/auth/email/verify", {"key": key}, content_type="application/json"
        )
        assert response.status_code == 200
        user = User.objects.get()
        assert user.email_verified is True
        assert client.get("/api/v1/me").json()["email_verified"] is True

    def test_login_success_writes_audit(self, client, user):
        response = login(client, user.email)
        assert response.status_code == 200
        assert response.json()["data"]["user"]["email"] == user.email
        assert AuditLog.objects.filter(user=user, action=AuditAction.LOGIN).exists()

    def test_login_is_case_insensitive_on_email(self, client, user):
        assert login(client, user.email.upper()).status_code == 200

    def test_failed_login_writes_audit_without_revealing_the_account(self, client, user):
        wrong = login(client, user.email, "wrong-password-123")
        unknown = login(client, "nobody@example.com", "wrong-password-123")
        assert wrong.status_code == unknown.status_code == 400
        assert wrong.json()["errors"][0]["code"] == unknown.json()["errors"][0]["code"]
        assert AuditLog.objects.filter(action=AuditAction.FAILED_LOGIN).count() == 2

    def test_progressive_lockout_blocks_even_the_right_password(self, client, user):
        for _ in range(5):
            login(Client(), user.email, "wrong-password-123")
        response = login(client, user.email)
        assert response.status_code in (400, 429)
        codes = (
            {e["code"] for e in response.json()["errors"]}
            if response.status_code == 400
            else {"rate"}
        )
        assert codes & {"too_many_login_attempts", "rate"}
        assert client.get("/api/v1/me").status_code == 401

    def test_session_and_logout(self, client, user):
        login(client, user.email)
        session = client.get(f"{AUTH}/auth/session")
        assert session.status_code == 200
        assert client.delete(f"{AUTH}/auth/session").status_code == 401
        assert client.get("/api/v1/me").status_code == 401
        assert AuditLog.objects.filter(user=user, action=AuditAction.LOGOUT).exists()


class TestPasswordRecovery:
    def test_unknown_email_gets_the_same_answer(self, client, user):
        known = client.post(
            f"{AUTH}/auth/password/request", {"email": user.email}, content_type="application/json"
        )
        unknown = client.post(
            f"{AUTH}/auth/password/request",
            {"email": "nobody@example.com"},
            content_type="application/json",
        )
        assert known.status_code == unknown.status_code == 200

    def test_reset_with_key_sets_password_and_audits(self, client, user):
        client.post(
            f"{AUTH}/auth/password/request", {"email": user.email}, content_type="application/json"
        )
        key = email_key("/account/password/reset/key/")
        response = client.post(
            f"{AUTH}/auth/password/reset",
            {"key": key, "password": "a-brand-new-passphrase"},
            content_type="application/json",
        )
        assert response.status_code in (200, 401)
        user.refresh_from_db()
        assert user.check_password("a-brand-new-passphrase")
        assert AuditLog.objects.filter(user=user, action=AuditAction.PASSWORD_RESET).exists()

    def test_change_password_ends_other_sessions(self, user):
        first, second = Client(), Client()
        login(first, user.email)
        login(second, user.email)
        response = first.post(
            f"{AUTH}/account/password/change",
            {"current_password": PASSWORD, "new_password": "another-long-passphrase"},
            content_type="application/json",
        )
        assert response.status_code == 200
        assert first.get("/api/v1/me").status_code == 200
        assert second.get("/api/v1/me").status_code == 401
        assert AuditLog.objects.filter(user=user, action=AuditAction.PASSWORD_CHANGE).exists()


class TestSessionsAndReauth:
    def test_list_sessions(self, client, user):
        login(client, user.email)
        response = client.get(f"{AUTH}/auth/sessions")
        assert response.status_code == 200
        assert len(response.json()["data"]) == 1

    def test_reauthenticate_with_password(self, client, user):
        login(client, user.email)
        response = client.post(
            f"{AUTH}/auth/reauthenticate", {"password": PASSWORD}, content_type="application/json"
        )
        assert response.status_code == 200


class TestCsrf:
    def test_unsafe_request_without_token_is_refused(self, user):
        client = Client(enforce_csrf_checks=True)
        response = login(client, user.email)
        assert response.status_code == 403

    def test_token_endpoint_unlocks_unsafe_requests(self, user):
        client = Client(enforce_csrf_checks=True)
        token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
        response = client.post(
            f"{AUTH}/auth/login",
            {"email": user.email, "password": PASSWORD},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        assert response.status_code == 200
        patch = client.patch("/api/v1/me", {"theme": "dark"}, content_type="application/json")
        assert patch.status_code == 403
        assert patch.json()["code"] == "permission_denied"


class TestGoogle:
    def test_provider_redirect_uses_pkce_and_minimal_scopes(self, client, settings):
        settings.SOCIALACCOUNT_PROVIDERS = {
            **settings.SOCIALACCOUNT_PROVIDERS,
            "google": {
                **settings.SOCIALACCOUNT_PROVIDERS["google"],
                "APPS": [{"client_id": "test-client", "secret": "test-secret", "key": ""}],
            },
        }
        response = client.post(
            f"{AUTH}/auth/provider/redirect",
            {
                "provider": "google",
                "callback_url": "http://app.testserver/account/provider/callback",
                "process": "login",
            },
        )
        assert response.status_code == 302
        location = response["Location"]
        assert location.startswith("https://accounts.google.com/")
        assert "code_challenge=" in location and "code_challenge_method=S256" in location
        scope = parse_qs(urlsplit(location).query)["scope"][0]
        assert set(scope.split()) == {"openid", "email", "profile"}
        assert "state=" in location

    def test_existing_verified_email_auto_connects(self, settings):
        assert settings.SOCIALACCOUNT_EMAIL_AUTHENTICATION is True
        assert settings.SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT is True
        assert settings.SOCIALACCOUNT_AUTO_SIGNUP is False


def test_email_address_rows_are_created_for_signups(client):
    signup(client)
    assert EmailAddress.objects.filter(email="nueva@example.com", verified=False).exists()
