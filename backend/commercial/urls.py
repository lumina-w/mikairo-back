from django.urls import path

from . import views

urlpatterns = [
    path("meta", views.MetaView.as_view()),
    path("health", views.HealthView.as_view()),
    path("accounts", views.AccountListView.as_view()),
    path("accounts/<str:account_id>", views.AccountDetailView.as_view()),
    path("events", views.EventListView.as_view()),
    path("activity/daily", views.ActivityDailyView.as_view()),
    path("plans", views.NotSupportedView.as_view()),
    path("subscriptions", views.NotSupportedView.as_view()),
    path("payments", views.NotSupportedView.as_view()),
]
