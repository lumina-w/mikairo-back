# Roadmap (kairo-back)

Last updated: 09-11-2026

> **No Phase 2 work starts until every MVP item is complete.**

Backend part of the roadmap. The full roadmap, with Phase 2, Phase 3+ and the
backlog of ideas, is
[`kairo-docs/docs/ROADMAP.md`](https://github.com/lumina-w/kairo-docs/blob/main/docs/ROADMAP.md);
this file only lists what changes in this repository and never adds items of
its own.

## MVP (backend deliverables)

- [ ] Repository setup: `dev` and `stg`, branch protection, `@lumina-w/dev-standards`, CI callers (`shared-ci-django.yml`, gitleaks, pip-audit, commitlint, PR title, base validation)
- [ ] Django project skeleton, settings per environment, Docker files, `.env.example`
- [ ] `core`: base model, user-scoped manager, RFC 9457 handler, cursor pagination, throttles, crypto helpers, audit
- [ ] `accounts`: email + password and Google via django-allauth, verification and recovery through Brevo, timezone, week start, language (item 1)
- [ ] `categories` (item 2)
- [ ] `habits`: habits, reminders, calendar link, archive, period evaluations (items 3, 5, 6)
- [ ] `logs` and `sync`: idempotent upsert, last-write-wins, pull cursor (item 4)
- [ ] `integrations/calendar`: Google provider, OAuth, encrypted tokens, incremental sync, orphan handling (item 10)
- [ ] `sessions`: presets, state transitions, focus time, log creation (item 11)
- [ ] `gamification`: milestones, coins, streak freeze (items 7, 14)
- [ ] `reports`: week header, weekly report, dashboard aggregates (items 8, 9, 12)
- [ ] `imports`: CSV template and import (item 13)
- [ ] Privacy: export and deletion jobs (item 15)
- [ ] Celery tasks and schedule of `kairo-docs/docs/architecture/background-jobs.md`
- [ ] Translations `es` and `en` complete
- [ ] Deployment scripts, backups and restore for the VPS

## Phase 2 and later

Not planned here. See the main roadmap.
