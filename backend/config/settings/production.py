"""Production and staging (same settings, different environment values)."""

from config.settings.base import *

DEBUG = False
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
SECURE_REDIRECT_EXEMPT = [r"^api/v1/health$"]
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=60 * 60 * 24 * 365)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

EMAIL_BACKEND = "anymail.backends.brevo.EmailBackend"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Fail closed: these must be explicit in production.
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS")
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS")
AUDIT_HASH_KEY = env("AUDIT_HASH_KEY")
ADMIN_URL_PATH = env("ADMIN_URL_PATH").strip("/") + "/"
CALENDAR_TOKEN_KEYS = env.list("CALENDAR_TOKEN_KEYS")

if INTERNAL_COMMERCIAL_API_ENABLED or INTERNAL_CATALOG_API_ENABLED:
    from django.core.exceptions import ImproperlyConfigured

    # Fail closed: the internal API never runs without both authentication layers.
    if INTERNAL_COMMERCIAL_EDGE not in ("cloudflare-access", "private-network"):
        raise ImproperlyConfigured(
            "INTERNAL_COMMERCIAL_EDGE must be cloudflare-access or private-network"
        )
    _required = [
        ("INTERNAL_COMMERCIAL_PUBLIC_KEYS", INTERNAL_COMMERCIAL_PUBLIC_KEYS),
        ("INTERNAL_COMMERCIAL_AUDIENCE", env("INTERNAL_COMMERCIAL_AUDIENCE", default="")),
        ("INTERNAL_COMMERCIAL_ISSUER", env("INTERNAL_COMMERCIAL_ISSUER", default="")),
    ]
    if INTERNAL_COMMERCIAL_EDGE == "cloudflare-access":
        _required += [
            ("CF_ACCESS_TEAM_DOMAIN", CF_ACCESS_TEAM_DOMAIN),
            ("CF_ACCESS_AUD", CF_ACCESS_AUD),
        ]
    _missing = [name for name, value in _required if not value]
    if _missing:
        raise ImproperlyConfigured(f"Internal API enabled without {', '.join(_missing)}")
