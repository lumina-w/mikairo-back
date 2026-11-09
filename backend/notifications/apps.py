from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    name = "notifications"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from integrations.signals import calendar_link_broken, calendar_sync_error
        from tracking.signals import habit_consolidated, milestone_achieved

        from .services import receivers

        milestone_achieved.connect(receivers.on_milestone, dispatch_uid="notify-milestone")
        habit_consolidated.connect(receivers.on_consolidated, dispatch_uid="notify-consolidated")
        calendar_link_broken.connect(receivers.on_link_broken, dispatch_uid="notify-link-broken")
        calendar_sync_error.connect(receivers.on_sync_error, dispatch_uid="notify-sync-error")
