from typing import Any

from habits.models import Habit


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
                "checkin_labels": ";".join(h.checkin_labels or []),
                "quick_adds": ";".join(str(v) for v in h.quick_adds or []),
                "status": h.status,
                "keep_logging": h.keep_logging,
                "current_streak": h.current_streak,
                "best_streak": h.best_streak,
                "created_at": h.created_at,
            }
        )
    return rows


def export_reminders(user: Any) -> list[dict[str, Any]]:
    from habits.models import Reminder

    return [
        {
            "id": str(r.id),
            "habit": str(r.habit_id),
            "local_time": r.local_time.strftime("%H:%M"),
            "days": ";".join(str(d) for d in r.days or []),
            "enabled": r.enabled,
        }
        for r in Reminder.objects.filter(user=user, habit__deleted_at__isnull=True)
    ]
