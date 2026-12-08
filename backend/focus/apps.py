from django.apps import AppConfig


class FocusConfig(AppConfig):
    name = "focus"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from core import registry
        from focus.services.presets import export_presets
        from focus.services.sessions import export_sessions, session_values

        registry.register_session_value_provider(session_values)
        registry.register_exporter("focus_sessions", export_sessions)
        registry.register_exporter("focus_presets", export_presets)
