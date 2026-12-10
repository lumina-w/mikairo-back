from typing import Any

from tracking.models import HabitLog, PeriodResult


def export_logs(user: Any) -> list[dict[str, Any]]:
    return [
        {
            "id": str(log.id),
            "habit": str(log.habit_id),
            "local_date": log.local_date,
            "value": log.value,
            "checkin_index": log.checkin_index,
            "negative_status": log.negative_status or "",
            "source": log.source,
            "note": log.note or "",
            "updated_at": log.updated_at,
        }
        for log in HabitLog.objects.live().filter(user=user).order_by("local_date", "created_at")
    ]


def export_period_results(user: Any) -> list[dict[str, Any]]:
    return [
        {
            "habit": str(r.habit_id),
            "period_start": r.period_start,
            "period_end": r.period_end,
            "total_value": r.total_value,
            "qualifying_days": r.qualifying_days,
            "met_minimum": r.met_minimum,
            "met_target": r.met_target,
            "protected_by_freeze": r.protected_by_freeze,
            "streak_after": r.streak_after,
        }
        for r in PeriodResult.objects.filter(user=user).order_by("period_start")
    ]
