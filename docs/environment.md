# Environment variables

Last updated: 10-11-2026

Variables the backend will read. Names and descriptions only: values live in
the VPS `.env` files and the CI secret stores, never in a repository. When the
project exists, `.env.example` carries the same names with placeholder values,
and every change here updates it in the same PR. Deployment view:
`mikairo-docs/docs/deployment/vps-hostinger.md`.

Legend: **S** secret, **C** configuration (not secret), **R** required in
production.

## Django

| Variable | Kind | Description |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | C, R | `config.settings.production` (staging and production), `local`, `test`; `ci` is the alias the shared CI uses |
| `SECRET_KEY` | S, R | Django secret key |
| `DEBUG` | C | Always false outside local development |
| `ALLOWED_HOSTS` | C, R | Hostnames served (`APP_DOMAIN` in production, `STAGING_APP_DOMAIN` in staging) |
| `CSRF_TRUSTED_ORIGINS` | C, R | The PWA origin only |
| `CORS_ALLOWED_ORIGINS` | C, R | The PWA origin only (SR-14) |
| `APP_NAME` | C, R | Product name shown in emails and messages; single place to rename the product |
| `APP_URL` | C, R | Public URL of the PWA, used in email links and allauth frontend URLs |
| `ADMIN_URL_PATH` | C, R | Path of the Django Admin (production refuses to start without it) |
| `PRIVACY_POLICY_VERSION` | C | Version the signup must accept, default `1`; served as `privacy_policy_version` in `GET /meta/enums` |
| `REAUTH_MAX_AGE_SECONDS` | C | How recent a reauthentication must be for `DELETE /me`, default 300 |
| `SECURE_SSL_REDIRECT` | C | Default true in production; the proxy terminates TLS |
| `SECURE_HSTS_SECONDS` | C | Default one year |
| `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` | C | Forced true in production |
| `DEFAULT_LANGUAGE` | C | `es` or `en`, fallback when no preference exists |
| `SESSION_COOKIE_AGE` | C | Session lifetime in seconds (SR-4) |
| `LOG_LEVEL` | C | Logging level |

## Database and cache

| Variable | Kind | Description |
|---|---|---|
| `DATABASE_URL` | S, R | PostgreSQL connection URL; without it the settings read `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` (what the shared CI sets) |
| `DB_CONN_MAX_AGE` | C | Persistent connection seconds, default 60 |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | S, R | Used by the Compose `postgres` service and to build `DATABASE_URL` there |
| `REDIS_URL` | S, R | Redis URL for cache, sessions and throttling (locmem without it) |
| `CELERY_BROKER_URL` | S, R | Celery broker (Redis) |
| `CELERY_RESULT_BACKEND` | S, R | Celery result backend (Redis) |

## Authentication and Google sign-in

| Variable | Kind | Description |
|---|---|---|
| `GOOGLE_OAUTH_CLIENT_ID` | C, R | OAuth client for sign-in (scopes `openid email profile`) |
| `GOOGLE_OAUTH_CLIENT_SECRET` | S, R | Its secret |

## Calendar integration

| Variable | Kind | Description |
|---|---|---|
| `GOOGLE_CALENDAR_CLIENT_ID` | C, R | OAuth client for the calendar connection (`calendar.readonly`) |
| `GOOGLE_CALENDAR_CLIENT_SECRET` | S, R | Its secret |
| `GOOGLE_CALENDAR_REDIRECT_URI` | C, R | Exact callback URI registered with Google |
| `CALENDAR_TOKEN_KEYS` | S, R | Fernet keys for OAuth tokens at rest, comma separated, newest first (MultiFernet, SR-11); never stored in the database or backups |
| `CALENDAR_SYNC_INTERVAL_MINUTES` | C | Incremental sync interval, default 15 |
| `CALENDAR_WINDOW_PAST_DAYS` | C | Cached window into the past, default 30 |
| `CALENDAR_WINDOW_FUTURE_DAYS` | C | Cached window into the future, default 60 |

## Email (Brevo)

| Variable | Kind | Description |
|---|---|---|
| `BREVO_API_KEY` | S, R | Brevo transactional API key (django-anymail) |
| `EMAIL_BACKEND` | C | Console by default outside production; production uses the anymail Brevo backend |
| `EMAIL_FROM_ADDRESS` | C, R | Verified sender address on `PRODUCT_DOMAIN` (`mikairo.co`) |
| `EMAIL_FROM_NAME` | C | Sender name (defaults to `APP_NAME`) |
| `SUPPORT_EMAIL` | C, R | Support and privacy mailbox shown in emails (`contact@luminaw.co` for now) |

## Gamification parameters

| Variable | Kind | Description |
|---|---|---|
| `COINS_PER_MINIMUM` | C | Coins for a period that closes meeting the minimum (R18), 5 |
| `COINS_PER_TARGET` | C | Extra coins when it also meets the target (R18), 5 |
| `STREAK_FREEZE_PRICE` | C | Price of a streak freeze (R19), 100 |
| `STREAK_FREEZE_WINDOW_HOURS` | C | Hours after a period closes to protect it (R19), 48 |
| `STREAK_FREEZE_MAX_AVAILABLE` | C | Most freezes with status `available` a user can hold (R19), 3; a purchase at the limit answers `422 freeze_limit_reached` |
| `AT_RISK_ELAPSED_RATIO` | C | Elapsed share of a period after which a habit is at risk, default 0.7 (R10) |

## Security and audit

| Variable | Kind | Description |
|---|---|---|
| `AUDIT_HASH_KEY` | S, R | HMAC key for the IP and user agent hashes of `AuditLog` (also hashes the `jti` in `InternalAccessLog`) |
| `INTERNAL_COMMERCIAL_API_ENABLED` | C | Serves `/internal/commercial/v1/` for Lúmina OS (mikairo-docs ADR 0015), default `false`; while off the namespace answers `404`. Production refuses to start with it on unless the variables below are set (the Cloudflare Access pair only in `cloudflare-access` mode) |
| `INTERNAL_COMMERCIAL_PUBLIC_KEYS` | C | JSON object `{"<kid>": "<PEM public key>"}` of Lúmina OS (EdDSA or ES256); keep two during a rotation, remove a `kid` to revoke it |
| `INTERNAL_COMMERCIAL_AUDIENCE`, `INTERNAL_COMMERCIAL_ISSUER` | C | `mikairo:<env>` and `lumina-os:<env>` with `env` one of `dev`, `stg`, `prod`; distinct per environment |
| `INTERNAL_COMMERCIAL_CONSENT_POLICY_VERSION` | C | First `PRIVACY_POLICY_VERSION` that names the internal analytics purpose, default `2`. `/accounts`, `/accounts/{id}` and `/events` serve only accounts whose accepted version runs from it to the current one, and only tombstones of accounts that had accepted; `/activity/daily` counts every user |
| `INTERNAL_COMMERCIAL_EDGE` | C | Network layer in front of the namespace: `cloudflare-access` (default) or `private-network` (the shared VPS, LW-STD-IPI ADR-013: requires the proxy hop header; set together with `INTERNAL_NETWORK` and `INTERNAL_SUBNET`) |
| `CF_ACCESS_TEAM_DOMAIN`, `CF_ACCESS_AUD` | C | `cloudflare-access` mode only: Cloudflare Access team domain and application audience tag of `/internal/*`; empty skips the edge check (local and tests only) |
| `PRODUCT_PROFILE_SUMMARY`, `PRODUCT_PROFILE_VALUE_PROPOSITION` | C | Product summary (up to 1000 characters) and commercial value proposition (up to 2000) served on `/internal/commercial/v1/profile` (contract 1.1.0); `display_name` there is `APP_NAME` and `product` the first part of `INTERNAL_COMMERCIAL_AUDIENCE`. Every `PRODUCT_PROFILE_*` variable is optional: unset is served as `null` or an empty list, never a default from code. A malformed value fails `manage.py check` (`commercial.E001`) and makes `/profile` answer `503 unavailable` |
| `PRODUCT_PROFILE_COMMERCIAL_STATUS` | C | `internal`, `beta`, `presale`, `live`, `paused` or `discontinued` |
| `PRODUCT_PROFILE_IN_PRODUCTION`, `PRODUCT_PROFILE_LAUNCHED_ON` | C | `true`/`false` (live for customers in production) and the launch date `YYYY-MM-DD` |
| `PRODUCT_PROFILE_<ENV>_APP_URL`, `PRODUCT_PROFILE_<ENV>_DOCS_URL`, `PRODUCT_PROFILE_<ENV>_API_URL` | C | Public app, documentation and API URLs per environment, `<ENV>` one of `PROD`, `STG`, `DEV`, `LOCAL`; an environment with none of the three is left out of the profile. `DOCS_URL` is the staff-only Swagger UI of that environment, `<app URL>/api/v1/docs/`; no default in code |
| `PRODUCT_PROFILE_CLIENTS` | C | JSON array of reference clients `{"name", "url", "segment"}` (organizations only, never individual users; at most 100) |
| `PRODUCT_PROFILE_LINKS` | C | JSON array `{"kind", "label", "url"}` of repositories, documentation and other development and product links; `kind` is `repository`, `documentation`, `design`, `dashboard`, `monitoring`, `status`, `support`, `legal`, `marketing` or `other` (at most 100) |
| `INTERNAL_CATALOG_API_ENABLED` | C | Serves `/internal/catalog/v1/` for Lúmina OS catalog writes (ADR 0016), default `false`; while off the namespace answers `404`. Shares the Lúmina OS key/edge checks above in production |
| `CATALOG_PRODUCT_SLUG` | C | Stable snake_case product identifier served in `/api/v1/public/product`, default `mikairo` |
| `CATALOG_DOCS_URL` | C | Public documentation site URL served in `/api/v1/public/product`, default `https://docs.mikairo.co` |
| `CATALOG_PUBLIC_CACHE_CONTROL` | C | `Cache-Control` header on `/api/v1/public/*` responses, default `public, max-age=300, stale-while-revalidate=600` |
| `CATALOG_REBUILD_WEBHOOK_URLS` | S | Comma-separated HTTPS deploy hook URLs (e.g. Vercel) triggered by Celery after catalog writes |
| `CATALOG_REBUILD_DEBOUNCE_SECONDS` | C | Debounce window in seconds before firing `CATALOG_REBUILD_WEBHOOK_URLS`, default `15` |

## Sync, exports and limits

| Variable | Kind | Description |
|---|---|---|
| `SYNC_MAX_OPERATIONS` | constant | Operations per push, 500; fixed by the contract (`maxItems`), not read from the environment |
| `IMPORT_TTL_HOURS` | C | Lifetime of a CSV import job before confirm (R20), default 24 |
| `TOMBSTONE_RETENTION_DAYS` | C | Retention of soft deletes, default 90 |
| `EXPORT_STORAGE_PATH` | C | Directory for export archives (outside the web root) |
| `EXPORT_LINK_TTL_HOURS` | C | Lifetime of an export download link, default 72 |
| `ACCOUNT_DELETION_GRACE_DAYS` | C | Grace period before deletion runs, default 7 |
| `API_RATE_LIMITS` | C | Overrides of the DRF throttle scopes as `scope=rate` pairs (`anon`, `user`, `sync`, `calendar_sync`, `calendar_connect`, `export`, `import`, `purchase`, `account_delete`) |

## Deployment, proxy and backups

Read by `deploy/compose.yml` and `deploy/scripts/` from `deploy/.env.<env>`
on the VPS (template: `deploy/env.example`; runbook: `docs/deployment.md`).
The application never reads them.

| Variable | Kind | Description |
|---|---|---|
| `API_IMAGE_REPOSITORY` | C, R | Registry path of the backend image without tag; `deploy.sh` appends `@<digest>` |
| `FRONT_IMAGE_REPOSITORY` | C, R | Registry path of the frontend image without tag; `deploy-front.sh` appends `@<digest>` |
| `APP_DOMAIN` | C, R | Hostname the proxy serves and the certificate covers |
| `ACME_EMAIL` | C, R | Contact for Let's Encrypt |
| `PROXY_HTTP_PORT`, `PROXY_HTTPS_PORT` | C | Published ports, default 80 and 443; staging uses others on the shared VPS |
| `PROXY_MODE` | C | `tls` (default: the proxy owns its ports and certificate) or `behind-edge` (see deployment.md, "Behind a shared edge proxy") |
| `EDGE_NETWORK`, `EDGE_ALIAS` | C | `behind-edge` only: Docker network of the shared edge and this proxy's name on it |
| `EDGE_SUBNET` | C | `behind-edge` only: IPv4 subnet of `EDGE_NETWORK`; the only source trusted for `X-Real-IP` |
| `INTERNAL_NETWORK`, `INTERNAL_SUBNET`, `INTERNAL_GATEWAY` | C | Production behind the shared VPS edge only: the private network shared with Lúmina OS production (`luminaw-os-mikairo`, `172.30.50.0/24`, created by root), its subnet and its gateway (`172.30.50.1`, the VPS host itself: `docker network inspect luminaw-os-mikairo -f '{{(index .IPAM.Config 0).Gateway}}'`). The proxy serves `/internal/` on port 8081 only to that subnet and denies the gateway; the three are set together and `deploy.sh` checks them against the network. Empty elsewhere (staging has no internal API) |
| `KAIRO_COMPOSE_PROJECT` | C | Compose project name; default `kairo-<env>` |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | S, R | The `db` service and the `DATABASE_URL` the app services get |
| `BACKUP_AGE_RECIPIENT` | C, R | age public key the dumps are encrypted to; the identity stays off the VPS |
| `BACKUP_DIR` | C, R | Local directory of the encrypted dumps and the cron logs |
| `BACKUP_REMOTE` | C, R in production | rclone destination of the off-VPS copy (SR-25) |
| `BACKUP_RETENTION_DAYS` | C | Local and remote retention, default 30 |
| `BACKUP_ALERT_EMAIL` | C | Receives failed backup and deploy alerts (sent with `BREVO_API_KEY`) |
| `GUNICORN_WORKERS`, `CELERY_CONCURRENCY` | C | Process sizing, default 3 and 2 |
| `STATUS_DISK_LIMIT`, `STATUS_MEMORY_MIN_MB` | C | Thresholds of the daily status email, default 85 % and 256 MB |

## Never in this list

Hostnames, IPs, account identifiers or real values. If a new variable is a
secret, mark it **S** and add it to the CI secret store of the environment,
never to a workflow file.
