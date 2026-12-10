from typing import Any

from django.db.models import Count, Q, QuerySet

from categories.models import Category


def categories_for(user: Any) -> QuerySet[Category]:
    return (
        Category.objects.live()
        .filter(user=user)
        .annotate(habits_count=Count("habits", filter=Q(habits__deleted_at__isnull=True)))
        .order_by("sort_order", "name", "id")
    )
