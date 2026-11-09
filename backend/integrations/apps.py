from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    name = "integrations"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from core import registry

        from .services.links import validate_calendar_link
        from .services.oauth import revoke_for_user

        registry.register_calendar_link_validator(validate_calendar_link)
        registry.register_deletion_hook(revoke_for_user)
        registry.register_purger(revoke_for_user)
