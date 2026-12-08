from django.apps import AppConfig


class GamificationConfig(AppConfig):
    name = "gamification"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from core import registry
        from gamification.services.coins import (
            export_freezes,
            export_transactions,
            on_period_evaluated,
        )
        from tracking.signals import period_evaluated

        period_evaluated.connect(on_period_evaluated, dispatch_uid="gamification-coins")
        registry.register_exporter("coin_transactions", export_transactions)
        registry.register_exporter("streak_freezes", export_freezes)
