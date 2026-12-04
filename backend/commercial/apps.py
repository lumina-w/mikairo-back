from django.apps import AppConfig


class CommercialConfig(AppConfig):
    name = "commercial"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from django.contrib.auth import get_user_model
        from django.db.models.signals import post_delete, post_save, pre_save

        from . import checks  # noqa: F401  (registers the profile system check)
        from .services.lifecycle import on_user_deleted, on_user_saved, remember_previous_status

        user_model = get_user_model()
        pre_save.connect(remember_previous_status, sender=user_model, dispatch_uid="commercial-pre")
        post_save.connect(on_user_saved, sender=user_model, dispatch_uid="commercial-saved")
        post_delete.connect(on_user_deleted, sender=user_model, dispatch_uid="commercial-erased")
