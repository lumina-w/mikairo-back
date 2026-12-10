from django.contrib import admin

from categories.models import Category


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "color", "deleted_at", "created_at")
    readonly_fields = ("id", "user", "change_seq", "created_at", "updated_at")
