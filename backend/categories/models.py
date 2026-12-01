from django.conf import settings
from django.db import models
from django.db.models.functions import Lower

from core.enums import CategoryColor
from core.models import BaseModel, ChangeSeqModel


class CategoryQuerySet(models.QuerySet["Category"]):
    def live(self) -> "CategoryQuerySet":
        return self.filter(deleted_at__isnull=True)


class Category(BaseModel, ChangeSeqModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="categories"
    )
    name = models.CharField(max_length=40)
    color = models.CharField(max_length=10, choices=CategoryColor.choices)
    sort_order = models.IntegerField(default=0)
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = CategoryQuerySet.as_manager()

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            models.UniqueConstraint(
                "user",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="uniq_live_category_name_per_user",
            ),
        ]

    def __str__(self) -> str:
        return self.name
