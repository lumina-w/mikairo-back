"""Category rules (MVP item 2)."""

from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from categories.models import Category
from core.errors import ApiError, ErrorCode, field_error
from core.models import update_with_change_seq


def _duplicate() -> ApiError:
    return ApiError(
        409,
        ErrorCode.DUPLICATE_NAME,
        _("You already have a category with that name."),
        errors={"name": [{"code": "duplicate_name", "message": str(_("Already in use."))}]},
    )


def _name_taken(user: Any, name: str, exclude_id: Any = None) -> bool:
    qs = Category.objects.live().filter(user=user, name__iexact=name.strip())
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    return qs.exists()


def create_category(user: Any, data: dict[str, Any]) -> Category:
    name = data["name"].strip()
    if _name_taken(user, name):
        raise _duplicate()
    try:
        with transaction.atomic():
            return Category.objects.create(
                user=user, name=name, color=data["color"], sort_order=data.get("sort_order", 0)
            )
    except IntegrityError as exc:  # concurrent create with the same name
        raise _duplicate() from exc


def update_category(category: Category, data: dict[str, Any]) -> Category:
    if "name" in data:
        name = data["name"].strip()
        if _name_taken(category.user, name, exclude_id=category.id):
            raise _duplicate()
        category.name = name
    for field in ("color", "sort_order"):
        if field in data:
            setattr(category, field, data[field])
    try:
        with transaction.atomic():
            category.save()
    except IntegrityError as exc:
        raise _duplicate() from exc
    return category


@transaction.atomic
def delete_category(category: Category, reassign_to: Any = None) -> None:
    """Soft delete; habits move to `reassign_to` or become uncategorized."""
    from habits.models import Habit

    target = None
    if reassign_to is not None:
        target = (
            Category.objects.live()
            .filter(user=category.user, id=reassign_to)
            .exclude(id=category.id)
            .first()
        )
        if target is None:
            raise field_error("reassign_to", "invalid", _("Choose another of your categories."))
    update_with_change_seq(
        Habit.objects.filter(user=category.user, category=category),
        category=target,
        updated_at=timezone.now(),
    )
    category.deleted_at = timezone.now()
    category.save(update_fields=["deleted_at", "updated_at"])
