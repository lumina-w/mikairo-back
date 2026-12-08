"""Data export (POST /me/export): JSON plus one CSV per section, in a ZIP."""

import csv
import io
import json
import logging
import zipfile
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.utils import timezone

from accounts.models import DataExport, ExportStatus
from accounts.services.mail import send_user_email
from core import registry
from core.audit import record
from core.models import AuditAction

logger = logging.getLogger(__name__)

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def neutralize(value: Any) -> Any:
    """Prevent CSV formula injection: text starting with a formula char gets a quote."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def export_profile(user: Any) -> list[dict[str, Any]]:
    return [
        {
            "email": user.email,
            "display_name": user.display_name,
            "locale": user.locale,
            "timezone": user.timezone,
            "week_start_day": user.week_start_day,
            "theme": user.theme,
            "privacy_policy_version": user.privacy_policy_version,
            "privacy_accepted_at": user.privacy_accepted_at,
            "sensitive_data_consent_at": user.sensitive_data_consent_at,
            "onboarding_completed_at": user.onboarding_completed_at,
            "notify_focus_phase_end": user.notify_focus_phase_end,
            "notify_weekly_report": user.notify_weekly_report,
            "created_at": user.created_at,
        }
    ]


def request_export(user: Any, request: Any = None) -> DataExport:
    export = DataExport.objects.create(user=user)
    record(AuditAction.DATA_EXPORT, user=user, request=request)
    from accounts.tasks import build_data_export

    build_data_export.delay(str(export.id))
    return export


def _csv_bytes(rows: list[dict[str, Any]]) -> bytes:
    buffer = io.StringIO()
    if rows:
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: neutralize("" if v is None else str(v)) for k, v in row.items()})
    return buffer.getvalue().encode("utf-8-sig")


def build_export(export_id: str) -> DataExport:
    export = DataExport.objects.select_related("user").get(id=export_id)
    if export.status != ExportStatus.PENDING:
        return export
    user = export.user
    try:
        sections = {name: func(user) for name, func in sorted(registry.exporters().items())}
        directory = settings.EXPORT_STORAGE_PATH / str(user.id)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{export.id}.zip"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(
                "data.json", json.dumps(sections, default=str, ensure_ascii=False, indent=2)
            )
            for name, rows in sections.items():
                archive.writestr(f"{name}.csv", _csv_bytes(rows))
        now = timezone.now()
        export.file_path = str(path)
        export.size_bytes = path.stat().st_size
        export.status = ExportStatus.READY
        export.ready_at = now
        export.expires_at = now + timedelta(hours=settings.EXPORT_LINK_TTL_HOURS)
        export.save()
    except Exception:
        logger.exception("export_failed", extra={"export_id": str(export.id)})
        export.status = ExportStatus.FAILED
        export.save(update_fields=["status", "updated_at"])
        return export
    try:
        send_user_email(user, "export_ready", {"export": export})
    except Exception:
        logger.exception("export_email_failed")
    return export
