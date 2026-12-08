from datetime import date
from typing import Any

from django.db.models import QuerySet

from tracking.models import HabitLog


def logs_for(user: Any, start: date, end: date, habit: Any = None) -> QuerySet[HabitLog]:
    qs = HabitLog.objects.live().filter(
        user=user, habit__deleted_at__isnull=True, local_date__range=(start, end)
    )
    if habit:
        qs = qs.filter(habit_id=habit)
    return qs
