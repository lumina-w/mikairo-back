from typing import Any

from ..models import Habit


def export_habits(user: Any) -> list[dict[str, Any]]:
    rows = []
    for h in Habit.objects.live().filter(user=user).select_related("category"):
        rows.append(
            {
                "id": str(h.id),
                "title": h.title,
                "description": h.description or "",
                "kind": h.kind,
                "category": h.category.name if h.category else "",
                "link_type": h.link_type,
                "unit": h.unit,
                "minimum": h.minimum,
                "target": h.target,
                "frequency": h.frequency,
                "schedule_days": ";".join(str(d) for d in h.schedule_days or []),
                "times_per_period": h.times_per_period,
                "checkins_per_day": h.checkins_per_day,
                "status": h.status,
                "current_streak": h.current_streak,
                "best_streak": h.best_streak,
                "created_at": h.created_at,
            }
        )
    return rows
