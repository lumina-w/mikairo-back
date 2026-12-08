from django.apps import AppConfig


class CategoriesConfig(AppConfig):
    name = "categories"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from categories.services.export import export_categories
        from core import registry

        registry.register_exporter("categories", export_categories)
