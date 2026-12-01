"""Stable error codes and the exception every service raises.

Codes are the contract's `ErrorCode` enum; they never change meaning.
"""

from typing import Any

from django.utils.translation import gettext_lazy as _


class ErrorCode:
    ACCOUNT_PENDING_DELETION = "account_pending_deletion"
    ACCOUNT_RESTORE_UNAVAILABLE = "account_restore_unavailable"
    VALIDATION_ERROR = "validation_error"
    CONFIRMATION_MISMATCH = "confirmation_mismatch"
    INVALID_CURSOR = "invalid_cursor"
    AUTHENTICATION_REQUIRED = "authentication_required"
    REAUTHENTICATION_REQUIRED = "reauthentication_required"
    PERMISSION_DENIED = "permission_denied"
    EMAIL_NOT_VERIFIED = "email_not_verified"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    NOT_ACCEPTABLE = "not_acceptable"
    STALE_UPDATE = "stale_update"
    DUPLICATE_NAME = "duplicate_name"
    CALENDAR_ALREADY_CONNECTED = "calendar_already_connected"
    CHECKIN_ALREADY_LOGGED = "checkin_already_logged"
    CALENDAR_CONNECTION_REQUIRED = "calendar_connection_required"
    CALENDAR_SERIES_INVALID = "calendar_series_invalid"
    HABIT_TRACKED_BY_SESSIONS = "habit_tracked_by_sessions"
    EXPORT_EXPIRED = "export_expired"
    PAYLOAD_TOO_LARGE = "payload_too_large"
    UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type"
    IDEMPOTENCY_KEY_REQUIRED = "idempotency_key_required"
    IDEMPOTENCY_KEY_REUSED = "idempotency_key_reused"
    RATE_LIMITED = "rate_limited"
    SERVER_ERROR = "server_error"


TITLES: dict[str, Any] = {
    ErrorCode.ACCOUNT_PENDING_DELETION: _("Account pending deletion"),
    ErrorCode.ACCOUNT_RESTORE_UNAVAILABLE: _("The deletion can no longer be cancelled here"),
    ErrorCode.VALIDATION_ERROR: _("Validation error"),
    ErrorCode.CONFIRMATION_MISMATCH: _("Confirmation does not match"),
    ErrorCode.INVALID_CURSOR: _("Invalid cursor"),
    ErrorCode.AUTHENTICATION_REQUIRED: _("Authentication required"),
    ErrorCode.REAUTHENTICATION_REQUIRED: _("Recent authentication required"),
    ErrorCode.PERMISSION_DENIED: _("Permission denied"),
    ErrorCode.EMAIL_NOT_VERIFIED: _("Email not verified"),
    ErrorCode.NOT_FOUND: _("Not found"),
    ErrorCode.METHOD_NOT_ALLOWED: _("Method not allowed"),
    ErrorCode.NOT_ACCEPTABLE: _("Not acceptable"),
    ErrorCode.STALE_UPDATE: _("The resource changed since you read it"),
    ErrorCode.DUPLICATE_NAME: _("That name is already in use"),
    ErrorCode.CALENDAR_ALREADY_CONNECTED: _("Calendar already connected"),
    "focus_habit_not_linked": _("Habit not linked to the calendar"),
    "focus_unit_not_time": _("Habit not measured in time"),
    "focus_calendar_not_connected": _("Calendar not connected"),
    "focus_calendar_link_broken": _("Calendar link broken"),
    "focus_session_running": _("A session is already running"),
    "focus_seconds_exceed_duration": _("Focused time exceeds the duration"),
    "preset_not_editable": _("Default presets are read-only"),
    "insufficient_coins": _("Not enough coins"),
    "freeze_limit_reached": _("Streak freeze limit reached"),
    "freeze_not_available": _("No streak freeze available"),
    "freeze_window_closed": _("The streak freeze window is closed"),
    "period_not_closed": _("The period is not closed yet"),
    "period_not_failed": _("The period was not failed"),
    "period_already_protected": _("The period is already protected"),
    "habit_logging_off": _("Logging is off for this archived habit"),
    "import_too_many_rows": _("Too many rows"),
    "import_invalid_encoding": _("The file is not UTF-8"),
    "import_invalid_header": _("Invalid header"),
    "import_has_errors": _("The import has errors"),
    "import_expired": _("Import expired"),
    "import_already_confirmed": _("Import already confirmed"),
    "sync_cursor_expired": _("Sync cursor expired"),
    "export_not_ready": _("Export not ready"),
    ErrorCode.CHECKIN_ALREADY_LOGGED: _("Already logged"),
    ErrorCode.CALENDAR_CONNECTION_REQUIRED: _("Calendar connection required"),
    ErrorCode.CALENDAR_SERIES_INVALID: _("Invalid calendar series"),
    ErrorCode.HABIT_TRACKED_BY_SESSIONS: _("This habit is tracked by focus sessions"),
    ErrorCode.EXPORT_EXPIRED: _("Export expired"),
    ErrorCode.PAYLOAD_TOO_LARGE: _("Payload too large"),
    ErrorCode.UNSUPPORTED_MEDIA_TYPE: _("Unsupported media type"),
    ErrorCode.IDEMPOTENCY_KEY_REQUIRED: _("Idempotency-Key header required"),
    ErrorCode.IDEMPOTENCY_KEY_REUSED: _("Idempotency-Key reused with another request"),
    ErrorCode.RATE_LIMITED: _("Too many requests"),
    ErrorCode.SERVER_ERROR: _("Server error"),
}


class ApiError(Exception):
    """Business or protocol error rendered as an RFC 9457 problem."""

    def __init__(
        self,
        status: int,
        code: str,
        detail: Any = None,
        *,
        errors: dict[str, list[dict[str, str]]] | None = None,
        extra: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.detail = detail
        self.errors = errors
        self.extra = extra or {}
        self.headers = headers or {}


def field_error(field: str, code: str, message: Any) -> ApiError:
    """400 validation_error for one field."""
    return ApiError(
        400,
        ErrorCode.VALIDATION_ERROR,
        _("One or more fields are invalid."),
        errors={field: [{"code": code, "message": str(message)}]},
    )


ERROR_CODES: list[str] = sorted(TITLES)
