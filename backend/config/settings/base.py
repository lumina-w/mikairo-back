"""Settings shared by every environment.

Every value that differs per environment or is secret comes from the
environment (django-environ); `docs/environment.md` lists the variables.
Environment modules: local, test (ci is an alias for the shared CI
workflow), production.
"""

from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent.parent
REPO_DIR = BASE_DIR.parent

env = environ.Env()
if (REPO_DIR / ".env").exists():
    environ.Env.read_env(REPO_DIR / ".env")

# ---------------------------------------------------------------- core
SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])
APP_NAME = env("APP_NAME")
APP_URL = env("APP_URL").rstrip("/")
ADMIN_URL_PATH = env("ADMIN_URL_PATH", default="admin/").strip("/") + "/"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "corsheaders",
    "django_celery_beat",
    "anymail",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "allauth.headless",
    "allauth.usersessions",
    "core",
    "accounts",
    "categories",
    "habits",
    "tracking",
    "integrations",
    "focus",
    "gamification",
    "notifications",
    "reports",
    "imports",
    "commercial",
    "catalog",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "allauth.usersessions.middleware.UserSessionsMiddleware",
    "core.middleware.UserLocaleMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.SecurityHeadersMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ---------------------------------------------------------------- database
if env("DATABASE_URL", default=""):
    DATABASES = {"default": env.db_url("DATABASE_URL")}
else:
    # Component variables, as the shared CI workflow of lumina-w/agents sets them.
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("DB_NAME"),
            "USER": env("DB_USER"),
            "PASSWORD": env("DB_PASSWORD"),
            "HOST": env("DB_HOST", default="localhost"),
            "PORT": env("DB_PORT", default="5432"),
        }
    }
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
DATABASES["default"]["ATOMIC_REQUESTS"] = False

# ---------------------------------------------------------------- cache and sessions
REDIS_URL = env("REDIS_URL", default="")
if REDIS_URL:
    CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}
    }
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"
SESSION_COOKIE_AGE = env.int("SESSION_COOKIE_AGE", default=60 * 60 * 24 * 30)
SESSION_SAVE_EVERY_REQUEST = True  # sliding idle timeout (SR-4)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = env.bool("SESSION_COOKIE_SECURE", default=True)
CSRF_COOKIE_HTTPONLY = True  # the token is read from GET /api/v1/auth/csrf
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = env.bool("CSRF_COOKIE_SECURE", default=True)
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
CSRF_HEADER_NAME = "HTTP_X_CSRFTOKEN"

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
CORS_ALLOW_CREDENTIALS = True
CORS_URLS_REGEX = r"^/api/.*$"
CORS_ALLOW_HEADERS = (
    "accept",
    "accept-language",
    "content-type",
    "x-csrftoken",
    "idempotency-key",
    "if-unmodified-since",
)

# ---------------------------------------------------------------- auth
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_RESET_TIMEOUT = 60 * 60  # 1 hour (SR-6)

# django-allauth, headless only (docs/api/README.md, "Authentication")
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_PREVENT_ENUMERATION = True
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS = 1
ACCOUNT_LOGOUT_ON_PASSWORD_CHANGE = False
ACCOUNT_EMAIL_UNKNOWN_ACCOUNTS = False  # never email addresses that have no account
ACCOUNT_REAUTHENTICATION_TIMEOUT = env.int("REAUTH_MAX_AGE_SECONDS", default=300)
ACCOUNT_SIGNUP_FORM_CLASS = "accounts.forms.SignupForm"
ACCOUNT_ADAPTER = "accounts.adapters.AccountAdapter"
# Rate limits, not passwords: the nosec marks silence bandit B105 on the key names.
ACCOUNT_RATE_LIMITS = {
    "login": "30/m/ip",
    "login_failed": "10/m/ip,5/5m/key",
    "signup": "20/h/ip",
    "confirm_email": "1/3m/key",
    "reset_password": "20/m/ip,5/m/key",  # nosec B105
    "reset_password_from_key": "20/m/ip",  # nosec B105
    "change_password": "5/m/user",  # nosec B105
    "reauthenticate": "10/m/user",
}
SOCIALACCOUNT_ADAPTER = "accounts.adapters.SocialAccountAdapter"
SOCIALACCOUNT_AUTO_SIGNUP = False  # the provider signup form collects the consent (Law 1581)
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
SOCIALACCOUNT_STORE_TOKENS = False
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APPS": [
            {
                "client_id": env("GOOGLE_OAUTH_CLIENT_ID", default=""),
                "secret": env("GOOGLE_OAUTH_CLIENT_SECRET", default=""),
                "key": "",
            }
        ],
        "SCOPE": ["openid", "email", "profile"],
        "AUTH_PARAMS": {"access_type": "online"},
        "OAUTH_PKCE_ENABLED": True,
    }
}
HEADLESS_ONLY = True
HEADLESS_CLIENTS = ("browser",)
# Email links point at the PWA routes of mikairo-docs frontend-architecture.md;
# the key travels as a query parameter (allauth url-encodes it there).
HEADLESS_FRONTEND_URLS = {
    "account_confirm_email": f"{APP_URL}/verify-email?key={{key}}",
    "account_reset_password": f"{APP_URL}/forgot-password",
    "account_reset_password_from_key": f"{APP_URL}/reset-password?key={{key}}",
    "account_signup": f"{APP_URL}/account/signup",
    "socialaccount_login_error": f"{APP_URL}/account/provider/callback",
}
USERSESSIONS_TRACK_ACTIVITY = True

# ---------------------------------------------------------------- i18n
LANGUAGE_CODE = "es"
LANGUAGES = [("es", "Español"), ("en", "English")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------- static
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# ---------------------------------------------------------------- DRF and schema
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["core.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.PagePagination",
    "PAGE_SIZE": 50,
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "DEFAULT_SCHEMA_CLASS": "core.schema.AutoSchema",
    "EXCEPTION_HANDLER": "core.exceptions.problem_exception_handler",
    # One proxy (nginx) in front of gunicorn: an anonymous client is counted by
    # the last X-Forwarded-For hop, the one nginx appends. Without it DRF uses
    # the whole header, which the client controls, so a new forged value per
    # request would escape the anonymous limits.
    "NUM_PROXIES": 1,
    "DEFAULT_THROTTLE_CLASSES": [
        "core.throttling.AnonThrottle",
        "core.throttling.UserThrottle",
        "core.throttling.ScopedThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "internal": "120/min",
        "user": "600/min",
        "sync": "60/min",
        "calendar_sync": "1/min",
        "calendar_connect": "10/hour",
        "export": "2/day",
        "import": "10/hour",
        "purchase": "20/hour",
        "account_delete": "3/hour",
        "account_restore": "20/hour",
        **env.dict("API_RATE_LIMITS", default={}),
    },
    "COERCE_DECIMAL_TO_STRING": False,
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    "UNICODE_JSON": True,
}

SPECTACULAR_SETTINGS = {
    "TITLE": f"{APP_NAME} API",
    "VERSION": "1.0.0",
    "OAS_VERSION": "3.1.0",
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    "SCHEMA_PATH_PREFIX_TRIM": True,
    "COMPONENT_SPLIT_REQUEST": True,
    "COMPONENT_SPLIT_PATCH": False,  # PATCH bodies are declared with optional fields
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.IsAdminUser"],
    # Swagger UI and ReDoc assets come from drf-spectacular-sidecar through
    # /static/, never from a CDN.
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
    "ENUM_NAME_OVERRIDES": {
        "Locale": "accounts.models.Locale",
        "Theme": "accounts.models.Theme",
        "ExportStatus": "accounts.models.ExportStatus",
    },
}

# ---------------------------------------------------------------- email
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_FROM_ADDRESS = env("EMAIL_FROM_ADDRESS", default="no-reply@localhost")
EMAIL_FROM_NAME = env("EMAIL_FROM_NAME", default=APP_NAME)
DEFAULT_FROM_EMAIL = f"{EMAIL_FROM_NAME} <{EMAIL_FROM_ADDRESS}>"
SERVER_EMAIL = DEFAULT_FROM_EMAIL
SUPPORT_EMAIL = env("SUPPORT_EMAIL", default="")
ANYMAIL = {"BREVO_API_KEY": env("BREVO_API_KEY", default="")}

# ---------------------------------------------------------------- celery
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default=REDIS_URL or "memory://")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default=REDIS_URL or "cache+memory://")
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_TASK_TIME_LIMIT = 15 * 60
CELERY_TASK_SOFT_TIME_LIMIT = 14 * 60
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TIMEZONE = "UTC"
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"
CELERY_BEAT_SCHEDULE = {
    "purge-deleted-accounts": {
        "task": "accounts.tasks.purge_deleted_accounts",
        "schedule": crontab(hour=3, minute=0),
    },
    "enqueue-period-evaluations": {
        "task": "tracking.tasks.enqueue_period_evaluations",
        "schedule": crontab(minute=5),
    },
    "enqueue-calendar-syncs": {
        "task": "integrations.tasks.enqueue_calendar_syncs",
        "schedule": crontab(minute="*/15"),
    },
    "purge-tombstones": {
        "task": "tracking.tasks.purge_tombstones",
        "schedule": crontab(hour=4, minute=0),
    },
    "cleanup-expired": {
        "task": "core.tasks.cleanup_expired",
        "schedule": crontab(hour=4, minute=30),
    },
    "prune-commercial-data": {
        "task": "commercial.tasks.prune_commercial_data",
        "schedule": crontab(hour=4, minute=45),
    },
    "snapshot-daily-activity": {
        "task": "commercial.tasks.snapshot_daily_activity",
        "schedule": crontab(hour=5, minute=30),  # 00:30 in the reporting timezone
    },
}

# ---------------------------------------------------------------- product settings
# Day boundary of the commercial activity counts served to Lúmina OS (ADR 0015).
COMMERCIAL_REPORTING_TIMEZONE = "America/Bogota"
# Internal commercial API (SR-27 to SR-30). Off by default; production checks below.
INTERNAL_COMMERCIAL_API_ENABLED = env.bool("INTERNAL_COMMERCIAL_API_ENABLED", default=False)
INTERNAL_COMMERCIAL_PUBLIC_KEYS: dict[str, str] = env.json(
    "INTERNAL_COMMERCIAL_PUBLIC_KEYS", default={}
)
INTERNAL_COMMERCIAL_AUDIENCE = env("INTERNAL_COMMERCIAL_AUDIENCE", default="mikairo:dev")
INTERNAL_COMMERCIAL_ISSUER = env("INTERNAL_COMMERCIAL_ISSUER", default="lumina-os:dev")
# First privacy policy version that names the internal analytics purpose (Law 1581,
# Decree 1377 art. 5): only accounts that accepted it, or a later one, leave Mikairo.
INTERNAL_COMMERCIAL_CONSENT_POLICY_VERSION = env.int(
    "INTERNAL_COMMERCIAL_CONSENT_POLICY_VERSION", default=2
)
# Network layer in front of the namespace (LW-STD-IPI ADR-013): `cloudflare-access`
# verifies the Access assertion; `private-network` requires the hop header that only
# the proxy's private server (deploy/nginx/templates/30-internal.conf.template) sets.
INTERNAL_COMMERCIAL_EDGE = env("INTERNAL_COMMERCIAL_EDGE", default="cloudflare-access")
CF_ACCESS_TEAM_DOMAIN = env("CF_ACCESS_TEAM_DOMAIN", default="")
CF_ACCESS_AUD = env("CF_ACCESS_AUD", default="")
# Commercial profile served on /internal/commercial/v1/profile (contract 1.1.0).
# Deployment configuration only: an unset variable is served as null or an empty
# list, never as a value written here. `docs/environment.md` lists the variables.
PRODUCT_PROFILE_SUMMARY = env("PRODUCT_PROFILE_SUMMARY", default=None)
PRODUCT_PROFILE_VALUE_PROPOSITION = env("PRODUCT_PROFILE_VALUE_PROPOSITION", default=None)
PRODUCT_PROFILE_COMMERCIAL_STATUS = env("PRODUCT_PROFILE_COMMERCIAL_STATUS", default=None)
PRODUCT_PROFILE_IN_PRODUCTION = env("PRODUCT_PROFILE_IN_PRODUCTION", default=None)
PRODUCT_PROFILE_LAUNCHED_ON = env("PRODUCT_PROFILE_LAUNCHED_ON", default=None)
PRODUCT_PROFILE_ENVIRONMENTS: dict[str, dict[str, str | None]] = {
    name: {
        kind: env(f"PRODUCT_PROFILE_{name.upper()}_{kind.upper()}", default=None)
        for kind in ("app_url", "docs_url", "api_url")
    }
    for name in ("prod", "stg", "dev", "local")
}
PRODUCT_PROFILE_CLIENTS = env("PRODUCT_PROFILE_CLIENTS", default=None)
PRODUCT_PROFILE_LINKS = env("PRODUCT_PROFILE_LINKS", default=None)
# Public product catalog API & internal Lúmina OS management (ADR 0016).
INTERNAL_CATALOG_API_ENABLED = env.bool("INTERNAL_CATALOG_API_ENABLED", default=False)
CATALOG_PRODUCT_SLUG = env("CATALOG_PRODUCT_SLUG", default="mikairo")
CATALOG_DOCS_URL = env("CATALOG_DOCS_URL", default="https://docs.mikairo.co")
CATALOG_PUBLIC_CACHE_CONTROL = env(
    "CATALOG_PUBLIC_CACHE_CONTROL",
    default="public, max-age=300, stale-while-revalidate=600",
)
CATALOG_REBUILD_WEBHOOK_URLS = env.list("CATALOG_REBUILD_WEBHOOK_URLS", default=[])
CATALOG_REBUILD_DEBOUNCE_SECONDS = env.int("CATALOG_REBUILD_DEBOUNCE_SECONDS", default=15)
ACCOUNT_DELETION_GRACE_DAYS = env.int("ACCOUNT_DELETION_GRACE_DAYS", default=7)
# How long the pending restore of a sign-in on an account pending deletion lasts.
ACCOUNT_RESTORE_WINDOW_SECONDS = 600
EXPORT_STORAGE_PATH = Path(env("EXPORT_STORAGE_PATH", default=str(REPO_DIR / "var" / "exports")))
EXPORT_LINK_TTL_HOURS = env.int("EXPORT_LINK_TTL_HOURS", default=72)
IDEMPOTENCY_TTL_HOURS = 24
AUDIT_HASH_KEY = env("AUDIT_HASH_KEY", default=SECRET_KEY)
CALENDAR_TOKEN_KEYS = env.list("CALENDAR_TOKEN_KEYS", default=[])
GOOGLE_CALENDAR_CLIENT_ID = env("GOOGLE_CALENDAR_CLIENT_ID", default="")
GOOGLE_CALENDAR_CLIENT_SECRET = env("GOOGLE_CALENDAR_CLIENT_SECRET", default="")
GOOGLE_CALENDAR_REDIRECT_URI = env("GOOGLE_CALENDAR_REDIRECT_URI", default="")
CALENDAR_WINDOW_PAST_DAYS = env.int("CALENDAR_WINDOW_PAST_DAYS", default=30)
CALENDAR_WINDOW_FUTURE_DAYS = env.int("CALENDAR_WINDOW_FUTURE_DAYS", default=60)
PRIVACY_POLICY_VERSION = env("PRIVACY_POLICY_VERSION", default="1")

# ---------------------------------------------------------------- logging
LOG_LEVEL = env("LOG_LEVEL", default="INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"scrub": {"()": "core.logging.ScrubFilter"}},
    "formatters": {"json": {"()": "core.logging.JsonFormatter"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "json", "filters": ["scrub"]},
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.request": {"level": "WARNING"},
        "django.security": {"level": "WARNING"},
        "celery": {"level": "INFO"},
    },
}

# ---------------------------------------------------------------- security headers
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
ADMIN_CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)

# ---------------------------------------------------------------- gamification (R18, R19)
COINS_PER_MINIMUM = env.int("COINS_PER_MINIMUM", default=5)
COINS_PER_TARGET = env.int("COINS_PER_TARGET", default=5)
STREAK_FREEZE_PRICE = env.int("STREAK_FREEZE_PRICE", default=100)
STREAK_FREEZE_WINDOW_HOURS = env.int("STREAK_FREEZE_WINDOW_HOURS", default=48)
STREAK_FREEZE_MAX_AVAILABLE = env.int("STREAK_FREEZE_MAX_AVAILABLE", default=3)
IMPORT_TTL_HOURS = env.int("IMPORT_TTL_HOURS", default=24)
IMPORT_MAX_BYTES = 1024 * 1024
IMPORT_MAX_ROWS = 500
AT_RISK_ELAPSED_RATIO = env.float("AT_RISK_ELAPSED_RATIO", default=0.7)

# ---------------------------------------------------------------- offline sync (R13)
SYNC_MAX_OPERATIONS = 500
SYNC_PULL_MAX_LIMIT = 1000
TOMBSTONE_RETENTION_DAYS = env.int("TOMBSTONE_RETENTION_DAYS", default=90)
