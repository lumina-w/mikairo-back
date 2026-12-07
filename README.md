# Mi Kairo Backend

Mi Kairo Backend: REST API and background jobs of the Mi Kairo habit tracker.

`mikairo-back` is the Django API of **Mikairo**, the habit tracking PWA by
Lúmina W.

Last updated: 07-12-2026

**Status: build phase.** Every MVP module of the API exists and every
operation of the approved contract is served: authentication and account,
categories, habits and tracking, the Today, Week and Calendar views, offline
sync, Google Calendar (read-only), focus sessions, coins and streak freezes,
notifications, the weekly report, CSV import and the dashboard. Deployment,
backup and restore scripts are in `deploy/`
([`docs/deployment.md`](docs/deployment.md)); the CD workflows follow
`mikairo-docs/docs/ROADMAP.md`.

## Quick start

```bash
cp .env.example .env
docker compose up --build
```

The API answers on `http://mikairo-back.localhost:8000/api/v1/health`. The local stack runs
the `dev` image (dependencies installed at build, source mounted for live
reload). Commands for tests, lint, types and security, run inside it:
[`CLAUDE.md`](CLAUDE.md), "Commands".

## Role within Mikairo

- Serves the `/api/v1/` REST API consumed by `mikairo-front` (same origin as the
  PWA).
- Owns every business rule (`mikairo-docs/docs/product/business-rules.md`): the
  server is the source of truth; the PWA mirrors some rules for offline
  feedback.
- Runs the background jobs: calendar sync, period evaluation, archive,
  milestones, weekly report, coins and streak freezes, exports, deletions,
  email.
- Integrates with Google Calendar (read-only) and Brevo (transactional email).

## Stack

| Layer | Choice | Decision |
|---|---|---|
| Language | Python 3.12 | ADR 0012 |
| Framework | Django 5.2, Django REST Framework, drf-spectacular (schema checked against the contract) | ADR 0001, ADR 0012 |
| Database | PostgreSQL | ADR 0001 |
| Background jobs | Celery, Celery Beat (database scheduler), Redis broker and result backend | ADR 0004 |
| Auth | django-allauth headless (email + password, Google), Argon2id, session cookies `httpOnly` + CSRF | ADR 0010 |
| Email | Brevo through django-anymail | ADR 0006 |
| Calendar | Google Calendar API, read-only, behind a connector interface | ADR 0005 |
| i18n | Django translations, `es` and `en` | ADR 0008 |
| Runtime | Docker Compose on a Hostinger VPS, reverse proxy with automatic TLS | ADR 0007 |

ADRs live in `mikairo-docs/docs/adr/`.

## Documentation

This repository keeps only backend-specific documents. Everything
product-wide is in [`mikairo-docs`](https://github.com/lumina-w/mikairo-docs),
the single source of truth.

| Document | Content |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | Django apps, layers, conventions |
| [`docs/api.md`](docs/api.md) | The contract in `mikairo-docs`, its copy in `contract/` and the contract test |
| [`docs/environment.md`](docs/environment.md) | Expected environment variables (names and descriptions only) |
| [`docs/security.md`](docs/security.md) | Security rules that apply to the backend |
| [`docs/deployment.md`](docs/deployment.md) | Deployment, backups, restore and CD on the VPS |
| [`docs/runbooks/`](docs/runbooks/) | Index of the operational procedures |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Backend part of the roadmap |
| [`docs/checkpoints/`](docs/checkpoints/) | Backend part of each dated checkpoint |
| [`docs/adr/`](docs/adr/) | Index of the ADRs that affect this repository |

Product-wide values (name, domains, contact): `mikairo-docs/docs/VARIABLES.md`.

## Working here

- Agents: [`CLAUDE.md`](CLAUDE.md) and [`AGENTS.md`](AGENTS.md).
- Contributing, branches, commits, PRs: [`CONTRIBUTING.md`](CONTRIBUTING.md).
- Vulnerability reports: [`SECURITY.md`](SECURITY.md).
- License: proprietary, all rights reserved ([`LICENSE`](LICENSE)).
