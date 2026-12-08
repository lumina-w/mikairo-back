from typing import Any

from core.enums import NotificationType
from notifications.models import Notification


def notify(user_id: Any, type_: str, payload: dict[str, Any]) -> Notification:
    return Notification.objects.create(user_id=user_id, type=type_, payload=payload)


def on_milestone(sender: Any, milestone: Any, **kwargs: Any) -> None:
    notify(
        milestone.user_id,
        NotificationType.MILESTONE,
        {
            "habit_id": str(milestone.habit_id),
            "milestone_id": str(milestone.id),
            "threshold_days": milestone.threshold_days,
        },
    )


def on_consolidated(sender: Any, habit: Any, **kwargs: Any) -> None:
    notify(habit.user_id, NotificationType.HABIT_CONSOLIDATED, {"habit_id": str(habit.id)})


def on_link_broken(sender: Any, habit: Any, **kwargs: Any) -> None:
    notify(habit.user_id, NotificationType.CALENDAR_LINK_BROKEN, {"habit_id": str(habit.id)})


def on_sync_error(sender: Any, connection: Any, code: str, **kwargs: Any) -> None:
    notify(connection.user_id, NotificationType.CALENDAR_SYNC_ERROR, {"error_code": code})


def on_weekly_report(user_id: Any, week_start: Any) -> None:
    notify(user_id, NotificationType.WEEKLY_REPORT, {"week_start": str(week_start)})


def export_notifications(user: Any) -> list[dict[str, Any]]:
    return [
        {"type": n.type, "payload": n.payload, "read_at": n.read_at, "created_at": n.created_at}
        for n in Notification.objects.filter(user=user).order_by("created_at")
    ]


def export_milestones(user: Any) -> list[dict[str, Any]]:
    from tracking.models import Milestone

    return [
        {
            "habit": str(m.habit_id),
            "threshold_days": m.threshold_days,
            "streak_started_on": m.streak_started_on,
            "achieved_at": m.achieved_at,
            "revoked_at": m.revoked_at,
        }
        for m in Milestone.objects.filter(user=user).order_by("achieved_at")
    ]
