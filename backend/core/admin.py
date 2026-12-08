from django.contrib import admin

from core.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("action", "created_at", "user_ref")
    list_filter = ("action",)
    readonly_fields = (
        "id",
        "user",
        "user_ref",
        "action",
        "ip_hash",
        "user_agent_hash",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
