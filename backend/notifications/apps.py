from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    name = "notifications"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from core import registry
        from integrations.signals import calendar_link_broken, calendar_sync_error
        from notifications.services import receivers
        from tracking.signals import habit_consolidated, milestone_achieved

        milestone_achieved.connect(receivers.on_milestone, dispatch_uid="notify-milestone")
        habit_consolidated.connect(receivers.on_consolidated, dispatch_uid="notify-consolidated")
        calendar_link_broken.connect(receivers.on_link_broken, dispatch_uid="notify-link-broken")
        calendar_sync_error.connect(receivers.on_sync_error, dispatch_uid="notify-sync-error")
        registry.register_exporter("notifications", receivers.export_notifications)
        registry.register_exporter("milestones", receivers.export_milestones)
