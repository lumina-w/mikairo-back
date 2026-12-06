# Roadmap (mikairo-back)

Last updated: 10-11-2026

> **No Phase 2 work starts until every MVP item is complete.**

Backend part of the roadmap. The full roadmap, with Phase 2, Phase 3+ and the
backlog of ideas, is
[`mikairo-docs/docs/ROADMAP.md`](https://github.com/lumina-w/mikairo-docs/blob/main/docs/ROADMAP.md);
this file only lists what changes in this repository and never adds items of
its own.

## MVP (backend deliverables)

- [ ] Repository setup: `dev` and `stg`, branch protection (required checks on `dev`), GitHub environments `staging` and `production` with the deploy secrets and variables (`docs/deployment.md`), `@lumina-w/dev-standards`, CI callers (`shared-ci-django.yml`, gitleaks, pip-audit, commitlint, PR title, base validation)
- [x] Django project skeleton, settings per environment, Docker files, `.env.example`, CI (ruff, black, mypy, pytest with PostgreSQL and Redis, pip-audit, bandit, contract test)
- [x] `core`: base model, owner scoping, RFC 9457 handler, pagination, throttles, idempotency, concurrency, MultiFernet, audit, structured logs
- [x] `accounts`: email + password and Google via django-allauth headless, verification and recovery, consent, timezone, week start, locale, theme, `/me`, export and deletion (items 1 and 15, account part)
- [x] `categories` (item 2)
- [x] `habits` and `tracking`: habits, reminders, logs, period results, streaks, archive, milestones (items 3, 5, 6, 7; milestone endpoints with notifications)
- [x] Aggregated views (`/today`, `/week`, `/calendar/*`) and sync (item 4)
- [x] `integrations`: Google Calendar provider, OAuth, encrypted tokens, incremental sync, broken links (item 10)
- [x] `focus`: presets, sessions, preconditions, block suggestion (item 11)
- [x] `gamification`, `notifications`, `reports`, `imports` (items 8, 9, 13, 14)
- [x] `dashboard` selectors (item 12)
- [x] Security hardening, final documentation, checkpoint
- [x] Celery tasks and schedule of `mikairo-docs/docs/architecture/background-jobs.md`
- [x] Translations `es` and `en` complete
- [x] Deployment scripts, backups and restore for the VPS (`deploy/`, `docs/deployment.md`)
- [x] CD workflows: image publish to GHCR and the deploy job (`cd-staging.yml`, `cd-production.yml`, `deploy-vps.yml`)

## Phase 2 and later

Not planned here. See the main roadmap.

## Future proposal: shared product catalog

- Integrate the shared catalog only when this future work is approved. Define how the backend validates published product data and, when billing exists, keeps prices and limits consistent with server enforcement and the payment provider. Isolate environments and do not add paid plans to the current MVP. See the product roadmap in `kairo-docs`.
