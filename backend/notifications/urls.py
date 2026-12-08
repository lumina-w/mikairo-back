from django.urls import path

from notifications import views

urlpatterns = [
    path("notifications", views.NotificationListView.as_view(), name="notifications"),
    path(
        "notifications/read-all",
        views.NotificationReadAllView.as_view(),
        name="notifications-read-all",
    ),
    path(
        "notifications/<uuid:id>/read",
        views.NotificationReadView.as_view(),
        name="notification-read",
    ),
    path("milestones", views.MilestoneListView.as_view(), name="milestones"),
    path("milestones/<uuid:id>/seen", views.MilestoneSeenView.as_view(), name="milestone-seen"),
]
