from django.urls import path

from habits import views

urlpatterns = [
    path("habits", views.HabitListView.as_view(), name="habits"),
    path("habits/<uuid:id>", views.HabitDetailView.as_view(), name="habit-detail"),
    path("habits/<uuid:id>/archive", views.HabitArchiveView.as_view(), name="habit-archive"),
    path("habits/<uuid:id>/unarchive", views.HabitUnarchiveView.as_view(), name="habit-unarchive"),
    path(
        "habits/<uuid:id>/reminders", views.HabitReminderListView.as_view(), name="habit-reminders"
    ),
    path("reminders/<uuid:id>", views.ReminderDetailView.as_view(), name="reminder-detail"),
]
