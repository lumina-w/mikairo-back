from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    name = "integrations"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from core import registry
        from integrations.services.links import validate_calendar_link
        from integrations.services.oauth import end_connection_on_deletion, revoke_for_user

        registry.register_calendar_link_validator(validate_calendar_link)
        registry.register_deletion_hook(end_connection_on_deletion)
        registry.register_purger(revoke_for_user)
