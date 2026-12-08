from django.contrib import admin

from habits.models import Habit


@admin.register(Habit)
class HabitAdmin(admin.ModelAdmin):
    list_display = ("id", "kind", "frequency", "status", "deleted_at", "created_at")
    list_filter = ("kind", "frequency", "status")
    readonly_fields = ("id", "user", "change_seq", "created_at", "updated_at")
