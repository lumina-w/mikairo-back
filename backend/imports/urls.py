from django.urls import path

from imports import views

urlpatterns = [
    path("imports/habits/template", views.ImportTemplateView.as_view(), name="import-template"),
    path("imports/habits", views.ImportUploadView.as_view(), name="import-upload"),
    path("imports/<uuid:id>/confirm", views.ImportConfirmView.as_view(), name="import-confirm"),
    path("imports/<uuid:id>", views.ImportDetailView.as_view(), name="import-detail"),
]
