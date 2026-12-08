from typing import Any

from categories.models import Category


def export_categories(user: Any) -> list[dict[str, Any]]:
    return [
        {
            "id": str(c.id),
            "name": c.name,
            "color": c.color,
            "sort_order": c.sort_order,
            "created_at": c.created_at,
        }
        for c in Category.objects.live().filter(user=user)
    ]
