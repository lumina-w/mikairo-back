from django.urls import path

from reports import dashboard_views as dash
from reports import views

urlpatterns = [
    path("dashboard/summary", dash.SummaryView.as_view(), name="dashboard-summary"),
    path("dashboard/habits", dash.HabitsView.as_view(), name="dashboard-habits"),
    path("dashboard/categories", dash.CategoriesView.as_view(), name="dashboard-categories"),
    path("dashboard/trend", dash.TrendView.as_view(), name="dashboard-trend"),
    path("dashboard/heatmap", dash.HeatmapView.as_view(), name="dashboard-heatmap"),
    path("dashboard/planned-vs-logged", dash.PlannedView.as_view(), name="dashboard-planned"),
    path("dashboard/focus", dash.FocusView.as_view(), name="dashboard-focus"),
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
