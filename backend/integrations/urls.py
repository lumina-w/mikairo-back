from django.urls import path

from integrations import views

urlpatterns = [
    path(
        "integrations/calendar",
        views.CalendarIntegrationView.as_view(),
        name="calendar-integration",
    ),
    path(
        "integrations/google-calendar/connect",
        views.GoogleConnectView.as_view(),
        name="google-connect",
    ),
    path(
        "integrations/google-calendar/callback",
        views.GoogleCallbackView.as_view(),
        name="google-callback",
    ),
    path(
        "integrations/google-calendar",
        views.GoogleDisconnectView.as_view(),
        name="google-disconnect",
    ),
    path(
        "integrations/calendar/sources",
        views.CalendarSourceListView.as_view(),
        name="calendar-sources",
    ),
    path(
        "integrations/calendar/sources/<uuid:id>",
        views.CalendarSourceDetailView.as_view(),
        name="calendar-source",
    ),
    path("integrations/calendar/sync", views.CalendarSyncView.as_view(), name="calendar-sync"),
    path("calendar/series", views.CalendarSeriesListView.as_view(), name="calendar-series"),
    path("calendar/events", views.CalendarEventsView.as_view(), name="calendar-events"),
]
