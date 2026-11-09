from django.apps import AppConfig


class HabitsConfig(AppConfig):
    name = "habits"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from core import registry

        from .services.export import export_habits

        registry.register_exporter("habits", export_habits)
