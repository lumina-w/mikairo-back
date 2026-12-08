from django.apps import AppConfig


class ReportsConfig(AppConfig):
    name = "reports"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from core import registry
        from reports.services.weekly import export_reports, on_period_evaluated, on_user_evaluated
        from tracking.signals import period_evaluated, user_evaluated

        user_evaluated.connect(on_user_evaluated, dispatch_uid="weekly-report")
        period_evaluated.connect(on_period_evaluated, dispatch_uid="weekly-report-refresh")
        registry.register_exporter("weekly_reports", export_reports)
