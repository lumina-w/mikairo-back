from django.apps import AppConfig


class TrackingConfig(AppConfig):
    name = "tracking"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from core import registry

        from .services.export import export_logs, export_period_results

        registry.register_exporter("habit_logs", export_logs)
        registry.register_exporter("period_results", export_period_results)
