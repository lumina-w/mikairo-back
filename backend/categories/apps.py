from django.apps import AppConfig


class CategoriesConfig(AppConfig):
    name = "categories"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from core import registry

        from .services.export import export_categories

        registry.register_exporter("categories", export_categories)
