from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from accounts.models import DataExport, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ("-created_at",)
    list_display = ("email", "display_name", "locale", "is_active", "is_staff", "created_at")
    list_filter = ("is_staff", "is_active", "locale")
    search_fields = ("email",)
    readonly_fields = ("id", "created_at", "updated_at", "last_login", "coin_balance")
    fieldsets = (
        (None, {"fields": ("id", "email", "password")}),
        ("Profile", {"fields": ("display_name", "locale", "timezone", "week_start_day", "theme")}),
        ("Status", {"fields": ("is_active", "email_verified", "deleted_at", "purge_after")}),
        ("Permissions", {"fields": ("is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "created_at", "updated_at")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),)


@admin.register(DataExport)
class DataExportAdmin(admin.ModelAdmin):
    list_display = ("id", "status", "created_at", "expires_at")
    readonly_fields = (
        "id",
        "user",
        "status",
        "file_path",
        "size_bytes",
        "ready_at",
        "expires_at",
        "created_at",
    )
