from django.urls import path

from tracking import view_views, views

urlpatterns = [
    path("logs", views.LogListView.as_view(), name="logs"),
    path("logs/<uuid:id>", views.LogDetailView.as_view(), name="log-detail"),
    path("habits/<uuid:id>/stats", views.HabitStatsView.as_view(), name="habit-stats"),
    path("habits/<uuid:id>/history", views.HabitHistoryView.as_view(), name="habit-history"),
    path("today", view_views.TodayView.as_view(), name="today"),
    path("week", view_views.WeekView.as_view(), name="week"),
    path("calendar/month", view_views.CalendarMonthView.as_view(), name="calendar-month"),
    path("calendar/days/<isodate:date>", view_views.CalendarDayView.as_view(), name="calendar-day"),
    path("sync/push", view_views.SyncPushView.as_view(), name="sync-push"),
    path("sync/pull", view_views.SyncPullView.as_view(), name="sync-pull"),
]
