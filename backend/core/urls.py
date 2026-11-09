from django.urls import path

from .views import EnumsView, HealthView

urlpatterns = [
    path("health", HealthView.as_view(), name="health"),
    path("meta/enums", EnumsView.as_view(), name="meta-enums"),
]
