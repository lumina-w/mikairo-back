from django.urls import path

from . import views

urlpatterns = [
    path("logs", views.LogListView.as_view(), name="logs"),
    path("logs/<uuid:id>", views.LogDetailView.as_view(), name="log-detail"),
    path("habits/<uuid:id>/stats", views.HabitStatsView.as_view(), name="habit-stats"),
    path("habits/<uuid:id>/history", views.HabitHistoryView.as_view(), name="habit-history"),
]
