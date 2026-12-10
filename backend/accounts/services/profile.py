"""Profile and preference changes (R1, R12)."""

from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone

from accounts.models import Locale


def _language_of(request: HttpRequest | None) -> str:
    code = (getattr(request, "LANGUAGE_CODE", "") or "")[:2]
    return code if code in Locale.values else settings.LANGUAGE_CODE


def apply_signup_profile(
    user: Any, data: dict[str, Any], *, request: HttpRequest | None = None
) -> None:
    """Store the signup fields and the privacy consent (Law 1581)."""
    now = timezone.now()
    user.display_name = data.get("display_name") or ""
    user.locale = data.get("locale") or _language_of(request)
    user.timezone = data.get("timezone") or "UTC"
    user.privacy_policy_version = data["privacy_policy_version"]
    user.privacy_accepted_at = now
    user.sensitive_data_consent_at = now if data.get("sensitive_data_consent") else None
    user.save()


@transaction.atomic
def update_profile(user: Any, data: dict[str, Any]) -> Any:
    """Apply a validated PATCH /me payload.

    Changing `timezone` or `week_start_day` takes effect from the current day
    and week: closed periods keep their boundaries (R1, R12); the evaluation
    services read the new values from the next run. `onboarding_completed`
    sets or clears `onboarding_completed_at`; the two `notify_*` flags are
    preferences of the alerts the PWA fires on the device.
    """
    fields = [
        "display_name",
        "locale",
        "timezone",
        "week_start_day",
        "theme",
        "notify_focus_phase_end",
        "notify_weekly_report",
    ]
    changed = []
    for name in fields:
        if name in data and getattr(user, name) != data[name]:
            setattr(user, name, data[name])
            changed.append(name)
    if "sensitive_data_consent" in data:
        wanted = bool(data["sensitive_data_consent"])
        if wanted and user.sensitive_data_consent_at is None:
            user.sensitive_data_consent_at = timezone.now()
            changed.append("sensitive_data_consent_at")
        elif not wanted and user.sensitive_data_consent_at is not None:
            user.sensitive_data_consent_at = None
            changed.append("sensitive_data_consent_at")
    if "onboarding_completed" in data:
        # True keeps the first completion time (idempotent); false clears it.
        if data["onboarding_completed"] and user.onboarding_completed_at is None:
            user.onboarding_completed_at = timezone.now()
            changed.append("onboarding_completed_at")
        elif not data["onboarding_completed"] and user.onboarding_completed_at is not None:
            user.onboarding_completed_at = None
            changed.append("onboarding_completed_at")
    if changed:
        user.save(update_fields=[*changed, "updated_at"])
    return user
