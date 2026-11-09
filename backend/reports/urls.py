from django.urls import path

from . import views

urlpatterns = [
    path("reports/weekly", views.WeeklyReportListView.as_view(), name="weekly-reports"),
    path(
        "reports/weekly/<isodate:week_start>",
        views.WeeklyReportDetailView.as_view(),
        name="weekly-report",
    ),
    path(
        "reports/weekly/<isodate:week_start>/read",
        views.WeeklyReportReadView.as_view(),
        name="weekly-report-read",
    ),
]
