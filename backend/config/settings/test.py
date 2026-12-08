"""Test settings: deterministic, no network, eager Celery.

PostgreSQL is required (DATABASE_URL or the DB_* variables); Redis is used
only by tests marked `redis` when REDIS_URL is set.
"""

import os

os.environ.setdefault("SECRET_KEY", "test-only-secret-key-not-used-anywhere-else")
os.environ.setdefault("APP_NAME", "TestApp")
os.environ.setdefault("APP_URL", "http://app.testserver")
os.environ.setdefault("CATALOG_PRODUCT_SLUG", "mikairo")
os.environ.setdefault("CATALOG_DOCS_URL", "https://docs.testserver")

from config.settings.base import *

DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
CORS_ALLOWED_ORIGINS = ["http://app.testserver"]
CSRF_TRUSTED_ORIGINS = ["http://app.testserver"]

# Fast hashing in tests; production keeps Argon2 first (tested in core.tests).
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
SESSION_ENGINE = "django.contrib.sessions.backends.db"

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"

EXPORT_STORAGE_PATH = REPO_DIR / "var" / "test-exports"  # conftest uses a tmp_path per test
AUDIT_HASH_KEY = "test-audit-key"
CALENDAR_TOKEN_KEYS = ["dGVzdC1rZXktdGVzdC1rZXktdGVzdC1rZXktdGVzdDA="]
GOOGLE_CALENDAR_CLIENT_ID = "test-calendar-client"
GOOGLE_CALENDAR_CLIENT_SECRET = "test-calendar-secret"  # noqa: S105  # nosec B105 - test value
GOOGLE_CALENDAR_REDIRECT_URI = "http://testserver/api/v1/integrations/google-calendar/callback"
LOGGING = {**LOGGING, "root": {"handlers": ["console"], "level": "WARNING"}}
MIDDLEWARE = [m for m in MIDDLEWARE if m != "whitenoise.middleware.WhiteNoiseMiddleware"]
