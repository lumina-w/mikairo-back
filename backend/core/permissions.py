"""Reusable authorization layer.

Every API endpoint is owner-only in the MVP. Keeping the rules here (and not
in each view) is what lets plans or teams be added later without touching
the views.
"""

from typing import Any

from django.db.models import Model, QuerySet
from rest_framework.permissions import BasePermission
from rest_framework.request import Request


class IsOwner(BasePermission):
    """Object-level check: the object belongs to the authenticated user."""

    def has_object_permission(self, request: Request, view: Any, obj: Model) -> bool:
        owner_id = getattr(obj, "user_id", None)
        return owner_id is not None and owner_id == request.user.pk


class OwnerScopedMixin:
    """Starts every queryset from the authenticated user (SR-1).

    Objects of another user are simply not in the queryset, so they answer
    404 and their existence is never revealed.
    """

    request: Request
    queryset: QuerySet[Any]
    owner_field = "user"

    def get_queryset(self) -> QuerySet[Any]:
        return self.queryset.filter(**{self.owner_field: self.request.user})
