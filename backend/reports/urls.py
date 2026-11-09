from django.urls import path, register_converter

from core.converters import IsoDateConverter

from . import views

register_converter(IsoDateConverter, "isodate")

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
