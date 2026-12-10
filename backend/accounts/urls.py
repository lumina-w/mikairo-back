from django.urls import include, path

from accounts.views import AccountRestoreView, CsrfView, ExportDetailView, ExportRequestView, MeView

urlpatterns = [
    path("auth/csrf", CsrfView.as_view(), name="auth-csrf"),
    path("auth/restore", AccountRestoreView.as_view(), name="auth-restore"),
    # django-allauth headless (browser client) and the provider callbacks.
    path("auth/", include("allauth.headless.urls")),
    path("auth/accounts/", include("allauth.urls")),
    path("me", MeView.as_view(), name="me"),
    path("me/export", ExportRequestView.as_view(), name="me-export"),
    path("me/exports/<uuid:id>", ExportDetailView.as_view(), name="me-export-detail"),
]
