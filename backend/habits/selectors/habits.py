from typing import Any

from django.db.models import Count, Prefetch, Q, QuerySet

from core.time import local_today
from habits.models import Habit, HabitConfigVersion


def habits_for(user: Any) -> QuerySet[Habit]:
    today = local_today(user)
    return (
        Habit.objects.live()
        .filter(user=user)
        .annotate(reminders_total=Count("reminders"))
        .prefetch_related(
            Prefetch(
                "config_versions",
                queryset=HabitConfigVersion.objects.filter(effective_from__gt=today).order_by(
                    "effective_from"
                ),
                to_attr="future_versions",
            )
        )
        .order_by("sort_order", "created_at", "id")
    )


def filter_habits(qs: QuerySet[Habit], params: Any) -> QuerySet[Habit]:
    if params.get("status"):
        qs = qs.filter(status=params["status"])
    if params.get("kind"):
        qs = qs.filter(kind=params["kind"])
    if params.get("link_type"):
        qs = qs.filter(link_type=params["link_type"])
    category = params.get("category")
    if category == "none":
        qs = qs.filter(category__isnull=True)
    elif category:
        qs = qs.filter(category_id=category)
    if params.get("search"):
        qs = qs.filter(Q(title__icontains=params["search"]))
    return qs
