from django.apps import AppConfig


class ImportsConfig(AppConfig):
    name = "imports"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from core import registry
        from imports.services.jobs import purge_expired_jobs

        registry.register_cleaner(purge_expired_jobs)
