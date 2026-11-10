"""Cancelling an account deletion by signing in during the grace period."""

from datetime import timedelta
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from allauth.core.exceptions import ImmediateHttpResponse
from django.contrib.sessions.middleware import SessionMiddleware
from django.core import mail
from django.test import Client, RequestFactory
from django.utils import timezone

from accounts.adapters import AccountAdapter
from accounts.models import User
from accounts.services.deletion import purge_due_accounts
from accounts.services.restoration import RESTORE_SESSION_KEY, is_pending_deletion
from conftest import AUTH, PASSWORD, login
from core.models import AuditAction, AuditLog

pytestmark = pytest.mark.django_db

RESTORE = "/api/v1/auth/restore"


def _delete_account(user):
    client = Client()
    login(client, user.email)
    client.post(
        f"{AUTH}/auth/reauthenticate", {"password": PASSWORD}, content_type="application/json"
    )
    response = client.delete(
        "/api/v1/me", {"confirm_email": user.email}, content_type="application/json"
    )
    assert response.status_code == 202
    user.refresh_from_db()
    return user


@pytest.fixture
def deleted(user):
    return _delete_account(user)


def _signed_in_pending(user):
    client = Client()
    response = login(client, user.email)
    assert response.status_code == 409
    return client


class TestLoginOnAccountPendingDeletion:
    def test_valid_credentials_answer_409_with_purge_after_and_no_session(self, deleted):
        client = Client()
        response = login(client, deleted.email)
        assert response.status_code == 409
        assert response["Content-Type"].startswith("application/problem+json")
        body = response.json()
        assert body["code"] == "account_pending_deletion"
        assert body["status"] == 409 and body["type"].endswith("/account_pending_deletion")
        assert body["purge_after"] == deleted.purge_after.isoformat().replace("+00:00", "Z")
        assert client.get("/api/v1/me").status_code == 401
        session = client.get(f"{AUTH}/auth/session").json()
        assert session["meta"]["is_authenticated"] is False

    def test_the_answer_is_translated(self, deleted):
        response = Client().post(
            f"{AUTH}/auth/login",
            {"email": deleted.email, "password": PASSWORD},
            content_type="application/json",
            HTTP_ACCEPT_LANGUAGE="es",
        )
        assert response.json()["title"] == "Cuenta pendiente de eliminación"

    def test_wrong_password_answers_like_any_failed_login(self, deleted):
        client = Client()
        response = login(client, deleted.email, "not-the-password-at-all")
        assert response.status_code == 400
        assert response.json()["errors"][0]["code"] == "email_password_mismatch"
        assert client.get(RESTORE).status_code == 410
        assert AuditLog.objects.filter(action=AuditAction.FAILED_LOGIN).exists()

    def test_the_session_key_is_rotated_when_the_restore_is_offered(self, deleted):
        client = Client()
        client.get("/api/v1/auth/csrf")
        client.session.save()
        planted = client.cookies["sessionid"].value if "sessionid" in client.cookies else None
        login(client, deleted.email)
        assert client.cookies["sessionid"].value != planted
        assert RESTORE_SESSION_KEY in client.session

    def test_after_purge_after_no_restore_is_offered(self, deleted):
        User.objects.filter(id=deleted.id).update(purge_after=timezone.now() - timedelta(minutes=1))
        client = Client()
        response = login(client, deleted.email)
        assert response.status_code == 401
        assert response.json()["meta"]["is_authenticated"] is False
        assert client.get(RESTORE).status_code == 410

    def test_an_inactive_account_without_deletion_gets_no_restore(self, user):
        User.objects.filter(id=user.id).update(is_active=False)
        client = Client()
        assert login(client, user.email).status_code == 401
        assert RESTORE_SESSION_KEY not in client.session

    def test_the_deletion_email_says_how_to_cancel(self, deleted):
        body = str(mail.outbox[-1].body)
        assert "http://app.testserver/login" in body
        assert deleted.purge_after.strftime("%Y-%m-%d") in body


class TestGoogleSignIn:
    def _request(self):
        request = RequestFactory().get("/api/v1/auth/accounts/google/login/callback/")
        SessionMiddleware(lambda r: None).process_request(request)
        return request

    def test_google_returns_to_the_pwa_with_the_error_and_keeps_the_restore(self, deleted):
        request = self._request()
        sociallogin = SimpleNamespace(state={"next": "http://app.testserver/auth/google?next=%2F"})
        with pytest.raises(ImmediateHttpResponse) as caught:
            AccountAdapter(request).pre_login(
                request,
                deleted,
                email_verification="none",
                signal_kwargs={"sociallogin": sociallogin},
                email=None,
                signup=False,
                redirect_url=None,
            )
        response = caught.value.response
        assert response.status_code == 302
        location = urlsplit(response["Location"])
        assert location.path == "/auth/google"
        query = parse_qs(location.query)
        assert query["error"] == ["account_pending_deletion"] and query["next"] == ["/"]
        assert request.session[RESTORE_SESSION_KEY]["user_id"] == str(deleted.id)

    def test_an_active_account_signs_in_normally(self, user):
        request = self._request()
        assert (
            AccountAdapter(request).pre_login(
                request,
                user,
                email_verification="none",
                signal_kwargs={},
                email=None,
                signup=False,
                redirect_url=None,
            )
            is None
        )


class TestRestore:
    def test_get_answers_the_purge_date(self, deleted):
        client = _signed_in_pending(deleted)
        response = client.get(RESTORE)
        assert response.status_code == 200
        assert response.json() == {
            "purge_after": deleted.purge_after.isoformat().replace("+00:00", "Z")
        }

    def test_post_restores_the_account_as_it_was_and_signs_in(self, deleted):
        client = _signed_in_pending(deleted)
        response = client.post(RESTORE)
        assert response.status_code == 200
        body = response.json()
        assert body["id"] == str(deleted.id) and body["email"] == deleted.email
        deleted.refresh_from_db()
        assert deleted.is_active and deleted.deleted_at is None and deleted.purge_after is None
        assert client.get("/api/v1/me").status_code == 200
        assert AuditLog.objects.filter(user=deleted, action=AuditAction.ACCOUNT_RESTORE).exists()
        assert AuditLog.objects.filter(user=deleted, action=AuditAction.LOGIN).exists()
        assert purge_due_accounts(now=timezone.now() + timedelta(days=30)) == 0
        assert login(Client(), deleted.email).status_code == 200

    def test_the_restore_is_single_use(self, deleted):
        client = _signed_in_pending(deleted)
        assert client.post(RESTORE).status_code == 200
        again = client.post(RESTORE)
        assert again.status_code == 410
        assert again.json()["code"] == "account_restore_unavailable"

    def test_a_failed_restore_still_consumes_the_pending_restore(self, deleted, settings):
        client = _signed_in_pending(deleted)
        settings.ACCOUNT_RESTORE_WINDOW_SECONDS = -1
        assert client.post(RESTORE).status_code == 410
        settings.ACCOUNT_RESTORE_WINDOW_SECONDS = 600
        assert client.post(RESTORE).status_code == 410
        deleted.refresh_from_db()
        assert not deleted.is_active

    def test_an_expired_restore_is_refused(self, deleted, settings):
        client = _signed_in_pending(deleted)
        settings.ACCOUNT_RESTORE_WINDOW_SECONDS = -1
        assert client.get(RESTORE).status_code == 410
        assert client.post(RESTORE).status_code == 410
        deleted.refresh_from_db()
        assert is_pending_deletion(deleted)

    def test_without_a_pending_restore_nothing_happens(self, deleted):
        client = Client()
        response = client.post(RESTORE)
        assert response.status_code == 410
        assert response["Content-Type"].startswith("application/problem+json")
        assert client.get(RESTORE).status_code == 410
        deleted.refresh_from_db()
        assert not deleted.is_active

    def test_another_session_cannot_use_the_restore(self, deleted):
        _signed_in_pending(deleted)
        assert Client().post(RESTORE).status_code == 410
        deleted.refresh_from_db()
        assert not deleted.is_active

    def test_a_tampered_entry_is_refused(self, deleted, other_user):
        client = _signed_in_pending(deleted)
        session = client.session
        session[RESTORE_SESSION_KEY] = {**session[RESTORE_SESSION_KEY], "user_id": "nope"}
        session.save()
        assert client.post(RESTORE).status_code == 410

    def test_a_restore_of_an_earlier_deletion_is_refused(self, deleted):
        client = _signed_in_pending(deleted)
        User.objects.filter(id=deleted.id).update(deleted_at=timezone.now())
        assert client.post(RESTORE).status_code == 410
        deleted.refresh_from_db()
        assert not deleted.is_active

    def test_an_account_already_purged_cannot_be_restored(self, deleted):
        client = _signed_in_pending(deleted)
        assert purge_due_accounts(now=timezone.now() + timedelta(days=8)) == 1
        assert client.post(RESTORE).status_code == 410
        assert not User.objects.filter(id=deleted.id).exists()

    def test_purge_after_passing_while_pending_is_refused(self, deleted):
        client = _signed_in_pending(deleted)
        User.objects.filter(id=deleted.id).update(purge_after=timezone.now() - timedelta(seconds=1))
        assert client.post(RESTORE).status_code == 410

    def test_delete_keeps_the_deletion(self, deleted):
        client = _signed_in_pending(deleted)
        assert client.delete(RESTORE).status_code == 204
        assert client.post(RESTORE).status_code == 410
        deleted.refresh_from_db()
        assert is_pending_deletion(deleted)
        assert client.get("/api/v1/me").status_code == 401
        assert Client().delete(RESTORE).status_code == 204  # idempotent

    def test_unsafe_methods_need_the_csrf_header(self, deleted):
        client = Client(enforce_csrf_checks=True)
        token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
        response = client.post(
            f"{AUTH}/auth/login",
            {"email": deleted.email, "password": PASSWORD},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        assert response.status_code == 409
        refused = client.post(RESTORE)
        assert refused.status_code == 403 and refused.json()["code"] == "permission_denied"
        assert client.delete(RESTORE).status_code == 403
        token = client.cookies["csrftoken"].value
        assert client.post(RESTORE, HTTP_X_CSRFTOKEN=token).status_code == 200

    def test_the_restore_is_rate_limited(self, deleted, monkeypatch):
        from core.throttling import ScopedThrottle

        monkeypatch.setattr(
            ScopedThrottle,
            "THROTTLE_RATES",
            {**ScopedThrottle.THROTTLE_RATES, "account_restore": "2/hour"},
        )
        client = _signed_in_pending(deleted)
        assert client.get(RESTORE).status_code == 200
        assert client.get(RESTORE).status_code == 200
        response = client.post(RESTORE)
        assert response.status_code == 429
        assert response.json()["code"] == "rate_limited"
        deleted.refresh_from_db()
        assert not deleted.is_active

    def test_nothing_of_the_restore_is_in_the_responses(self, deleted):
        client = Client()
        response = login(client, deleted.email)
        session_id = client.cookies["sessionid"].value
        assert session_id not in response.content.decode()
        assert "restore" not in response.json()
        assert "issued_at" not in client.get(RESTORE).content.decode()
