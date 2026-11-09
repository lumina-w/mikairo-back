from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "accounts"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from core import registry

        from . import signals  # noqa: F401
        from .services.export import export_profile
        from .services.exports_cleanup import purge_expired_exports

        registry.register_exporter("profile", export_profile)
        registry.register_cleaner(purge_expired_exports)
