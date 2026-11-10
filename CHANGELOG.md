# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
the Lúmina W release standard (`docs/release-standard.md` in
`@lumina-w/dev-standards`). Dates are `DD-MM-YYYY`.

## [Unreleased]

### Added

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
