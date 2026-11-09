# Environment variables

Last updated: 09-11-2026

Variables the backend will read. Names and descriptions only: values live in
the VPS `.env` files and the CI secret stores, never in a repository. When the
project exists, `.env.example` carries the same names with placeholder values,
and every change here updates it in the same PR. Deployment view:
`kairo-docs/docs/deployment/vps-hostinger.md`.

Legend: **S** secret, **C** configuration (not secret), **R** required in
production.

## Django

| Variable | Kind | Description |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | C, R | Settings module per environment (`config.settings.production`, ...) |
| `SECRET_KEY` | S, R | Django secret key |
| `DEBUG` | C | Always false outside local development |
| `ALLOWED_HOSTS` | C, R | Hostnames served (`APP_DOMAIN` in production, `STAGING_APP_DOMAIN` in staging) |
| `CSRF_TRUSTED_ORIGINS` | C, R | The PWA origin only |
| `CORS_ALLOWED_ORIGINS` | C, R | The PWA origin only (SR-14) |
| `APP_NAME` | C, R | Product name shown in emails and messages; single place to rename the product |
| `APP_URL` | C, R | Public URL of the PWA, used in email links |
| `DEFAULT_LANGUAGE` | C | `es` or `en`, fallback when no preference exists |
| `SESSION_COOKIE_AGE` | C | Session lifetime in seconds (SR-4) |
| `LOG_LEVEL` | C | Logging level |

## Database and cache

| Variable | Kind | Description |
|---|---|---|
| `DATABASE_URL` | S, R | PostgreSQL connection URL (alternatively the `POSTGRES_*` set below) |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` | S, R | PostgreSQL connection parts, used by the Compose `db` service |
| `REDIS_URL` | S, R | Redis URL for throttling and cache |
| `CELERY_BROKER_URL` | S, R | Celery broker (Redis) |
| `CELERY_RESULT_BACKEND` | S, R | Celery result backend (Redis) |

## Authentication and Google sign-in

| Variable | Kind | Description |
|---|---|---|
| `GOOGLE_OAUTH_CLIENT_ID` | C, R | OAuth client for sign-in (scopes `openid email profile`) |
| `GOOGLE_OAUTH_CLIENT_SECRET` | S, R | Its secret |
| `AUTH_RATE_LIMITS` | C | Overrides for the `auth` and `auth_account` throttle scopes |

## Calendar integration

| Variable | Kind | Description |
|---|---|---|
| `GOOGLE_CALENDAR_CLIENT_ID` | C, R | OAuth client for the calendar connection (`calendar.readonly`) |
| `GOOGLE_CALENDAR_CLIENT_SECRET` | S, R | Its secret |
| `GOOGLE_CALENDAR_REDIRECT_URI` | C, R | Exact callback URI registered with Google |
| `CALENDAR_TOKEN_ENCRYPTION_KEY` | S, R | Key for encrypting OAuth tokens at rest (SR-11); never stored in the database or backups |
| `CALENDAR_TOKEN_KEY_VERSION` | C, R | Current key version, for rotation |
| `CALENDAR_SYNC_INTERVAL_MINUTES` | C | Incremental sync interval, default 15 |
| `CALENDAR_SYNC_PAST_DAYS` | C | Initial sync window into the past, default 30 |
| `CALENDAR_SYNC_FUTURE_DAYS` | C | Initial sync window into the future, default 90 |

## Email (Brevo)

| Variable | Kind | Description |
|---|---|---|
| `BREVO_API_KEY` | S, R | Brevo transactional API key |
| `EMAIL_FROM_ADDRESS` | C, R | Verified sender address on `PRODUCT_DOMAIN` (`kairo.co`) |
| `EMAIL_FROM_NAME` | C | Sender name (defaults to `APP_NAME`) |
| `SUPPORT_EMAIL` | C, R | Support and privacy mailbox shown in emails (`contact@luminaw.co` for now) |

## Gamification parameters

| Variable | Kind | Description |
|---|---|---|
| `COINS_PER_MET_PERIOD` | C | Coins for a met period (R18), 5 |
| `COINS_PER_FULL_ACHIEVEMENT` | C | Extra coins when the target is reached (R18), 5 |
| `COINS_PER_CLEAN_DAY` | C | Coins per clean day of a negative habit (R18), 5 |
| `COINS_MILESTONE_BONUS` | C | Coins per milestone (R18), 5 |
| `STREAK_FREEZE_COST` | C | Price of a streak freeze (R19), 100 |
| `MAX_FREEZES_PER_HABIT_WEEK` | C | Freeze cap per habit and week, default 1 (R19) |
| `AT_RISK_ELAPSED_RATIO` | C | Elapsed share of a period after which a habit is at risk, default 0.7 (R10) |

## Sync, exports and limits

| Variable | Kind | Description |
|---|---|---|
| `SYNC_MAX_ENTRIES` | C | Maximum entries per push, default 500 |
| `TOMBSTONE_RETENTION_DAYS` | C | Retention of soft deletes, default 90 |
| `EXPORT_STORAGE_PATH` | C | Directory for export archives (outside the web root) |
| `EXPORT_LINK_TTL_HOURS` | C | Lifetime of an export download link, default 72 |
| `ACCOUNT_DELETION_GRACE_DAYS` | C | Grace period before deletion runs, default 7 |
| `API_RATE_LIMITS` | C | Overrides for the `sync`, `calendar_sync`, `export`, `import` and `default` throttle scopes |

## Never in this list

Hostnames, IPs, account identifiers or real values. If a new variable is a
secret, mark it **S** and add it to the CI secret store of the environment,
never to a workflow file.
