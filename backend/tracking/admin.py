from django.contrib import admin

from tracking.models import PeriodResult


@admin.register(PeriodResult)
class PeriodResultAdmin(admin.ModelAdmin):
    list_display = (
        "habit_id",
        "period_start",
        "period_end",
        "met_minimum",
        "met_target",
        "streak_after",
    )
    readonly_fields = [f.name for f in PeriodResult._meta.fields]
