from django.contrib import admin

from integrations.models import CalendarConnection


@admin.register(CalendarConnection)
class CalendarConnectionAdmin(admin.ModelAdmin):
    list_display = ("id", "provider", "status", "last_synced_at", "last_error")
    exclude = ("access_token", "refresh_token")
    readonly_fields = (
        "id",
        "user",
        "provider",
        "status",
        "scopes",
        "last_synced_at",
        "last_error",
        "token_expires_at",
    )
