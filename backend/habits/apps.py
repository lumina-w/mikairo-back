from django.apps import AppConfig


class HabitsConfig(AppConfig):
    name = "habits"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from core import registry
        from habits.services.export import export_habits, export_reminders

        registry.register_exporter("habits", export_habits)
        registry.register_exporter("reminders", export_reminders)
