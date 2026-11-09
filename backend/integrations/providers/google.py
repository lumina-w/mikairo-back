"""Google Calendar, read-only (scope calendar.readonly), OAuth 2.0 with PKCE."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.utils import timezone

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = (
    "https://oauth2.googleapis.com/token"  # noqa: S105  # nosec B105 - endpoint, not a secret
)
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/calendar/v3"
SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
TIMEOUT = 15


class ProviderError(Exception):
    def __init__(self, code: str, status: int | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


@dataclass
class TokenSet:
    access_token: str
    refresh_token: str
    expires_at: datetime
    scopes: list[str]


@dataclass
class SyncResult:
    events: list[dict[str, Any]] = field(default_factory=list)
    next_sync_token: str = ""
    full_resync_required: bool = False


def _raise_for(response: requests.Response) -> None:
    if response.status_code == 410:
        raise ProviderError("sync_token_expired", 410)
    if response.status_code in (401,):
        raise ProviderError("invalid_grant", 401)
    if response.status_code == 400 and "invalid_grant" in response.text:
        raise ProviderError("invalid_grant", 400)
    if response.status_code in (403, 429) and "ate" in response.text.lower():
        raise ProviderError("rate_limited", response.status_code)
    if response.status_code >= 400:
        raise ProviderError("provider_error", response.status_code)


class GoogleCalendarProvider:
    key = "google"

    def __init__(self) -> None:
        self.client_id = settings.GOOGLE_CALENDAR_CLIENT_ID
        self.client_secret = settings.GOOGLE_CALENDAR_CLIENT_SECRET
        self.redirect_uri = settings.GOOGLE_CALENDAR_REDIRECT_URI

    def authorization_url(self, state: str, code_challenge: str) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "false",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return f"{AUTH_URL}?{urlencode(params)}"

    def _tokens(self, data: dict[str, Any], refresh_token: str = "") -> TokenSet:  # nosec B107
        return TokenSet(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token") or refresh_token,
            expires_at=timezone.now() + timedelta(seconds=int(data.get("expires_in", 3600))),
            scopes=data.get("scope", "").split(),
        )

    def exchange_code(self, code: str, verifier: str) -> TokenSet:
        response = requests.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "redirect_uri": self.redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": verifier,
            },
            timeout=TIMEOUT,
        )
        _raise_for(response)
        return self._tokens(response.json())

    def refresh(self, refresh_token: str) -> TokenSet:
        response = requests.post(
            TOKEN_URL,
            data={
                "refresh_token": refresh_token,
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "grant_type": "refresh_token",
            },
            timeout=TIMEOUT,
        )
        _raise_for(response)
        return self._tokens(response.json(), refresh_token)

    def revoke(self, token: str) -> None:
        requests.post(REVOKE_URL, data={"token": token}, timeout=TIMEOUT)

    def list_calendars(self, access_token: str) -> list[dict[str, Any]]:
        response = requests.get(
            f"{API}/users/me/calendarList",
            headers={"Authorization": f"Bearer {access_token}"},
            params={"minAccessRole": "reader"},
            timeout=TIMEOUT,
        )
        _raise_for(response)
        return [
            {
                "id": item["id"],
                "name": item.get("summary", ""),
                "color": item.get("backgroundColor", ""),
                "primary": bool(item.get("primary")),
            }
            for item in response.json().get("items", [])
        ]

    def sync_events(
        self,
        access_token: str,
        calendar_id: str,
        sync_token: str,
        time_min: datetime,
        time_max: datetime,
    ) -> SyncResult:
        params: dict[str, Any] = {"singleEvents": "true", "maxResults": 250}
        if sync_token:
            params["syncToken"] = sync_token
        else:
            params["timeMin"] = time_min.isoformat()
            params["timeMax"] = time_max.isoformat()
        result = SyncResult()
        while True:
            response = requests.get(
                f"{API}/calendars/{requests.utils.quote(calendar_id, safe='')}/events",
                headers={"Authorization": f"Bearer {access_token}"},
                params=params,
                timeout=TIMEOUT,
            )
            if response.status_code == 410:
                result.full_resync_required = True
                return result
            _raise_for(response)
            data = response.json()
            result.events.extend(data.get("items", []))
            if data.get("nextPageToken"):
                params["pageToken"] = data["nextPageToken"]
                continue
            result.next_sync_token = data.get("nextSyncToken", "")
            return result
