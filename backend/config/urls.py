"""URL configuration. Every API path lives under /api/v1/."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, register_converter

from core.converters import IsoDateConverter

# Registered once, before the app URLconfs that use `<isodate:...>` are imported.
register_converter(IsoDateConverter, "isodate")

api_v1 = [
    path("", include("core.urls")),
    path("", include("accounts.urls")),
    path("", include("categories.urls")),
    path("", include("habits.urls")),
    path("", include("tracking.urls")),
    path("", include("integrations.urls")),
    path("", include("focus.urls")),
    path("", include("gamification.urls")),
    path("", include("notifications.urls")),
    path("", include("reports.urls")),
    path("", include("imports.urls")),
    path("public/", include("catalog.public_urls")),
]

urlpatterns = [
    path("api/v1/", include(api_v1)),
    # Internal API for Lúmina OS (mikairo-docs ADR 0015); off unless enabled.
    path("internal/commercial/v1/", include("commercial.urls")),
    # Internal catalog management API for Lúmina OS (ADR 0016); off unless enabled.
    path("internal/catalog/v1/", include("catalog.internal_urls")),
    path(settings.ADMIN_URL_PATH, admin.site.urls),
]

handler404 = "core.views.not_found"
handler500 = "core.views.server_error"
