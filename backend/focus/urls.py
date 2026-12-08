from django.urls import path

from focus import views

urlpatterns = [
    path("focus/presets", views.FocusPresetListView.as_view(), name="focus-presets"),
    path("focus/presets/<uuid:id>", views.FocusPresetDetailView.as_view(), name="focus-preset"),
    path("focus/sessions", views.FocusSessionListView.as_view(), name="focus-sessions"),
    path("focus/sessions/<uuid:id>", views.FocusSessionDetailView.as_view(), name="focus-session"),
    path("focus/current-block", views.CurrentBlockView.as_view(), name="focus-current-block"),
]
