from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "accounts"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from accounts import signals  # noqa: F401
        from accounts.services.export import export_profile
        from accounts.services.exports_cleanup import purge_expired_exports
        from core import registry

        registry.register_exporter("profile", export_profile)
        registry.register_cleaner(purge_expired_exports)
