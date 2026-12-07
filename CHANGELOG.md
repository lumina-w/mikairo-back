# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
the Lúmina W release standard (`docs/release-standard.md` in
`@lumina-w/dev-standards`). Dates are `DD-MM-YYYY`.

## [Unreleased]

### Added

- 04-12-2026: the OpenAPI reference for Lúmina W developers on the app
  domain of every environment: `/api/v1/schema/` (the approved contract,
  servers set to the current host, no `/internal/` path), `/api/v1/docs/`
  (Swagger UI) and `/api/v1/redoc/`, `is_staff` sessions only. Assets are
  self-hosted with `drf-spectacular-sidecar` (new dependency).

### Changed

- 07-12-2026: documentation standard of engineering-standards (issue 93):
  `CLAUDE.md` imports `AGENTS.md` and keeps only critical and Claude Code
  notes, `AGENTS.md` holds the commands, conventions and constraints,
  `README.md`, `SECURITY.md` and `CONTRIBUTING.md` follow the templates (with
  the "Branches and commits" section) and `LICENSE` uses the standard
  proprietary text.
- 03-12-2026: the internal commercial API serves accounts, events and
  tombstones only for accounts that accepted a privacy policy version from
  `INTERNAL_COMMERCIAL_CONSENT_POLICY_VERSION` (default `2`) to the current
  one (Law 1581, Decree 1377 art. 5). Tombstones record that consent
  (`commercial` migration `0005`). Daily activity counts are unchanged.
- 02-12-2026: the product domain is `mikairo.co` (owner): the contract's
  servers, the problem `type` base URI (`https://mikairo.co/problems/`), the
  catalog contract and the `CATALOG_DOCS_URL` default (`docs.mikairo.co`)
  move from `kairo.co`; the catalog's support email default is
  `contact@luminaw.co`, the support mailbox in `VARIABLES.md`.
- 02-12-2026: LW-STD-IPI Phase 4 hardening of the internal API. `/meta`
  reports standard 1.2.0. `/accounts` pages on a new `(updated_at, id)` index
  (`accounts` migration `0003`, built `CONCURRENTLY`) with a range-scan cursor
  predicate. Malformed `limit`, cursors, instants and dates answer `400`
  instead of `500`. The private server on port 8081 denies the bridge gateway
  (the VPS host) through the new required `INTERNAL_GATEWAY`. New command
  `internal_api_report` summarizes the access log and exits 1 on an anomaly.
- 02-12-2026: LW-STD-IPI 1.1.0 (ADR-013): the internal API can sit behind a
  private network to Lúmina OS production instead of Cloudflare Access
  (`INTERNAL_COMMERCIAL_EDGE=private-network`, `INTERNAL_NETWORK`,
  `INTERNAL_SUBNET`): the proxy serves `/internal/` on port 8081 only to that
  subnet and Django requires its hop header. Production only; staging has no
  internal API.
- 02-12-2026: the internal commercial API implements contract 1.0.2
  (dev-standards `v0.7.3`): a method other than `GET` or `HEAD` answers `405`
  with code `method_not_allowed` instead of `invalid_parameter`.

### Added (internal commercial integration, owner decision of 01-12-2026)

- 02-12-2026: internal API `/internal/commercial/v1/` for Lúmina OS (`meta`,
  `health`, `accounts`, `accounts/{id}`, `events`, `activity/daily`; `plans`,
  `subscriptions` and `payments` answer `404 capability_not_supported`),
  off unless `INTERNAL_COMMERCIAL_API_ENABLED`. Cloudflare Access assertion
  plus a Lúmina OS JWT assertion (new dependency `PyJWT`), scopes, throttle
  `internal` (120/min per key), `InternalAccessLog`, tombstone
  `account_created_at` (migration `commercial 0003`), vendored contract
  `contract/internal-commercial/v1/` (dev-standards `v0.7.2`), Nginx
  `location /internal/` and zone `kairo_internal`, settings
  `INTERNAL_COMMERCIAL_*` and `CF_ACCESS_*`.
- 01-12-2026: app `commercial` (mikairo-docs ADR 0015, pilot of LW-STD-IPI
  1.0.1): append-only `CommercialEvent` outbox written from `User` signals in
  the same transaction as the change (`account.created`, `account.updated`,
  `account.deleted`, `account.erased`), gap-free `sequence` from
  `commercial_event_seq` under its own advisory lock, `CommercialTombstone`
  on purge, daily `ActivityDaily` counts cut at `America/Bogota`
  (`COMMERCIAL_REPORTING_TIMEZONE`), beat tasks `snapshot-daily-activity`
  (05:30 UTC) and `prune-commercial-data` (04:45 UTC), and migration
  `commercial 0002_synthetic_account_events` (one synthetic
  `account.created` per existing account). `User.save()` now runs inside a
  transaction. No endpoint yet.

### Added (deletion cancel, owner decision of 10-11-2026)

- 10-11-2026: a sign-in with valid credentials on an account pending deletion
  opens no session and offers to cancel the deletion: the password login
  answers `409 account_pending_deletion` with `purge_after` (RFC 9457) and
  the Google callback returns to the PWA with
  `error=account_pending_deletion`. The pending restore lives in the server
  session (key rotated, bound to the user and the deletion, single use, 10
  minutes). `GET /auth/restore` answers its `purge_after`, `POST
  /auth/restore` reactivates the account and signs in (`AuditLog`
  `account_restore` plus `login`), `DELETE /auth/restore` drops it. Error
  codes `account_pending_deletion` and `account_restore_unavailable`, rate
  limit scope `account_restore` (20/hour), migration
  `core 0004_add_account_restore_audit_action`, `ACCOUNT_RESTORE_WINDOW_SECONDS`.
- 10-11-2026: the `account_deleted` email says that signing in before the
  purge date cancels the deletion (es and en).

### Changed (deletion cancel)

- 10-11-2026: the account deletion hook of `integrations` breaks the links
  of calendar-linked habits (R14) when it revokes the connection, so a
  restored account shows the broken link state until it connects Google
  Calendar again. The purger keeps only revoking.

### Added (design gaps, owner decisions of 10-11-2026)

- 10-11-2026: at most `STREAK_FREEZE_MAX_AVAILABLE` (3) available streak
  freezes per user; a purchase at the limit answers `422
  freeze_limit_reached` and charges nothing. `Wallet` and `/meta/enums`
  expose the limit.
- 10-11-2026: `User.onboarding_completed_at` (set and cleared with `PATCH /me
  {"onboarding_completed": ...}`, existing accounts migrated to their
  creation time) and the synced alert preferences `notify_focus_phase_end`
  and `notify_weekly_report`; all three in the export.
- 10-11-2026: `Habit.checkin_labels`, `Habit.quick_adds` (positive habits
  only) and `Habit.keep_logging`, in the serializers, sync pull and export;
  `/meta/enums` limits `checkin_label_max` and `quick_adds_max` and
  `privacy_policy_version`.
- 10-11-2026: `Today.week_days` (the counts of `/calendar/month` for the
  current week), `CalendarSource.events_this_week`, and the weekly report
  `best_streak` per habit and in the summary with `days_due` and `days_met`
  (stored reports backfilled by a data migration).

### Changed (design gaps)

- 10-11-2026: `CategoryColor` follows the design palette; stored `red`,
  `yellow` and `pink` categories are migrated to `rose`, `indigo` and
  `fuchsia` (new `change_seq`, so devices pull them).
- 10-11-2026: archived habits never appear in `/today`. With `keep_logging =
  false` an archived habit is not evaluated (no results, no coins, streak
  paused) and new logs and sessions answer `422 habit_logging_off`; the
  paused ranges are stored in `habits.HabitPause` (docs/architecture.md).

### Fixed

- 10-11-2026: verification and password reset emails link to the PWA routes
  of `frontend-architecture.md` (`/verify-email?key=`, `/forgot-password`,
  `/reset-password?key=`) instead of the allauth default paths.
- 10-11-2026: anonymous rate limits could be escaped with a new forged
  `X-Forwarded-For` value per request (DRF used the whole header). They now
  count the last hop, the one nginx appends (`NUM_PROXIES = 1`).
- 10-11-2026: an incremental `/sync/pull` could skip a change committed late
  by a slow transaction. Writers of pulled rows now hold a PostgreSQL
  advisory lock from their first `change_seq` to their commit, and pulls and
  push cursors stop at the committed watermark (ADR 0013 in `kairo-docs`).

### Added

- 10-11-2026: `deploy/scripts/cloudflare-ips.sh` and the weekly cron entry:
  nginx takes the visitor's address from `CF-Connecting-IP`, only on
  connections from Cloudflare's published ranges, now that Cloudflare proxies
  both app hostnames (owner decision).
- 10-11-2026: daily status email of each environment
  (`deploy/scripts/status-report.sh`, in the cron of `install-cron.sh`):
  disk, memory, services, last backup and deployed digest, OK or ATTENTION.

### Changed

- 10-11-2026: the weekly report is generated by the Celery task
  `generate_weekly_report`, queued after commit, instead of inside the
  request or job that closed or edited the week (background-jobs.md).

- 10-11-2026: CD workflows: `cd-staging.yml` (push to `stg`) and
  `cd-production.yml` (push to `main`) build, scan and push the image with
  the shared `shared-cd-docker-publish.yml` and deploy its digest with the
  new reusable `deploy-vps.yml` (SSH with a pinned host key, checkout of the
  building commit, `deploy/scripts/deploy.sh`); manual redeploy of an
  existing digest; deploys gated by `VPS_DEPLOY_ENABLED`.

- 10-11-2026: deployment for the Hostinger VPS in `deploy/`: Compose stack
  per environment (proxy, api, worker, beat, db, redis; migrate and certbot
  as one-off tools) running images pinned by digest, Nginx with TLS, security
  headers, rate limits, body sizes and the admin allowlist; `deploy.sh` with
  pre-deploy backup, migrations, health check and automatic rollback;
  `backup-db.sh` (pg_dump encrypted with age, off-VPS copy with rclone,
  30-day retention, failure alert through Brevo); `restore-db.sh`;
  `certificate.sh`; `install-cron.sh`; tests with a fake `docker` against a
  local PostgreSQL and the `deploy-scripts` CI job; `docs/deployment.md`.

- 09-11-2026: the rest of the MVP API on one branch (`feat/backend-mvp`):
  `integrations` (Google Calendar read-only: OAuth with PKCE, encrypted
  tokens, sources, series and instances cache, incremental sync, broken
  links), `focus` (presets, sessions, R15 preconditions, R16 midnight split),
  `gamification` (coins per period with idempotent adjustments, streak
  freezes), `notifications` and milestones, `reports` (weekly report and the
  dashboard), `imports` (CSV template, validation, preview, confirm), the
  Today, Week and Calendar views, offline sync push and pull with
  `SyncTombstone`, the daily tombstone purge, the complete export sections,
  and the contract test in strict mode in CI.

- 09-11-2026: `categories`, `habits` and `tracking`: categories with palette
  colors and reassignment, habits with validation, configuration versions
  (R6), reminders, archive and soft delete, idempotent logs with check-in
  slots and negative days, the evaluation engine (periods, streaks, R8
  archive, R9 milestones), stats and history, the hourly evaluation job, and
  the `change_seq` sequence for sync.
- 09-11-2026: Django project skeleton (Python 3.12, Django 5.2, DRF,
  drf-spectacular, Celery with celery-beat), settings per environment,
  Docker image and Compose stack, CI (shared Django workflow, quality job,
  security audit), `core` building blocks, `accounts` with django-allauth
  headless authentication, `/me`, data export and account deletion,
  translations `es` and `en`, the vendored API contract and its test.

### Added

- 09-11-2026: branches `dev` and `stg`; shared flow callers of `lumina-w/agents`
  (byte-identical), `ci.yml` with gitleaks, Dependabot for GitHub Actions;
  shared git flow text recopied from `@lumina-w/dev-standards` 0.6.2.
- 09-11-2026: repository base files (`README.md`, `CLAUDE.md`, `AGENTS.md`,
  `CONTRIBUTING.md`, `SECURITY.md`, `LICENSE`, `.editorconfig`,
  `.gitignore`, `.commitlintrc.json`, `.github/`, `.claude/`) and backend
  documentation (`docs/architecture.md`, `docs/api.md`,
  `docs/environment.md`, `docs/security.md`, `docs/ROADMAP.md`, first
  checkpoint, ADR index). No application code.
