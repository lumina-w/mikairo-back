from django.urls import path

from core.views import (
    ApiReferenceRedocView,
    ApiReferenceSchemaView,
    ApiReferenceSwaggerView,
    EnumsView,
    HealthView,
)

urlpatterns = [
    path("health", HealthView.as_view(), name="health"),
    path("meta/enums", EnumsView.as_view(), name="meta-enums"),
    # OpenAPI reference, Lúmina W developers (staff) only.
    path("schema/", ApiReferenceSchemaView.as_view(), name="api-schema"),
    path("docs/", ApiReferenceSwaggerView.as_view(), name="api-docs"),
    path("redoc/", ApiReferenceRedocView.as_view(), name="api-redoc"),
]
