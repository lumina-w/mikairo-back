# kairo-back

REST API and background jobs of **Kairo** (provisional name), the habit
tracking PWA by Lúmina W.

Last updated: 09-11-2026

**Status: Documentation phase, no application code yet.** No Django project,
app, model, migration or endpoint exists in this repository. The
documentation below describes what will be built, MVP only.

## Role within Kairo

- Serves the `/api/v1/` REST API consumed by `kairo-front` (same origin as the
  PWA).
- Owns every business rule (`kairo-docs/docs/product/business-rules.md`): the
  server is the source of truth; the PWA mirrors some rules for offline
  feedback.
- Runs the background jobs: calendar sync, period evaluation, archive,
  milestones, weekly report, coins and streak freezes, exports, deletions,
  email.
- Integrates with Google Calendar (read-only) and Brevo (transactional email).

## Stack

| Layer | Choice | Decision |
|---|---|---|
| Framework | Django, Django REST Framework | ADR 0001 |
| Database | PostgreSQL | ADR 0001 |
| Background jobs | Celery, Celery Beat (database scheduler), Redis broker and result backend | ADR 0004 |
| Auth | django-allauth (email + password, Google), session cookies `httpOnly` + CSRF | ADR 0010 |
| Email | Brevo | ADR 0006 |
| Calendar | Google Calendar API, read-only, behind a connector interface | ADR 0005 |
| i18n | Django translations, `es` and `en` | ADR 0008 |
| Runtime | Docker Compose on a Hostinger VPS, reverse proxy with automatic TLS | ADR 0007 |

ADRs live in `kairo-docs/docs/adr/`.

## Documentation

This repository keeps only backend-specific documents. Everything
product-wide is in [`kairo-docs`](https://github.com/lumina-w/kairo-docs),
the single source of truth.

| Document | Content |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | Django apps, layers, conventions |
| [`docs/api.md`](docs/api.md) | Pointer to the OpenAPI design document in `kairo-docs` |
| [`docs/environment.md`](docs/environment.md) | Expected environment variables (names and descriptions only) |
| [`docs/security.md`](docs/security.md) | Security rules that apply to the backend |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Backend part of the roadmap |
| [`docs/checkpoints/`](docs/checkpoints/) | Backend part of each dated checkpoint |
| [`docs/adr/`](docs/adr/) | Index of the ADRs that affect this repository |

Undecided values (product name, domain, support email): `kairo-docs/docs/VARIABLES.md`.

## Working here

- Agents: [`CLAUDE.md`](CLAUDE.md) and [`AGENTS.md`](AGENTS.md).
- Contributing, branches, commits, PRs: [`CONTRIBUTING.md`](CONTRIBUTING.md).
- Vulnerability reports: [`SECURITY.md`](SECURITY.md).
- License: proprietary, all rights reserved ([`LICENSE`](LICENSE)).
