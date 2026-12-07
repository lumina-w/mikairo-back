# Mi Kairo Backend

Mi Kairo Backend: REST API and background jobs of the Mi Kairo habit tracker.

[![CI](https://github.com/lumina-w/mikairo-back/actions/workflows/ci.yml/badge.svg?branch=dev)](https://github.com/lumina-w/mikairo-back/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/lumina-w/mikairo-back)](https://github.com/lumina-w/mikairo-back/releases)
[![License](https://img.shields.io/badge/license-Proprietary-blue)](/LICENSE)

## Contents

<!-- toc -->
- [Overview](#overview)
- [Environments](#environments)
- [Stack](#stack)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Architecture](#architecture)
- [API](#api)
- [Deployment](#deployment)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [Security](#security)
- [License](#license)
<!-- tocstop -->

## Overview

The REST API and Celery jobs of Mi Kairo, the habit tracking PWA by Lúmina W.
Every MVP module exists and every operation of the approved contract is
served: authentication and account, categories, habits and tracking, the
Today, Week and Calendar views, offline sync, Google Calendar (read-only),
focus sessions, coins and streak freezes, notifications, the weekly report,
CSV import and the dashboard.

- Serves the `/api/v1/` REST API consumed by the PWA, on the same origin.
- Owns every business rule (`mikairo-docs/docs/product/business-rules.md`):
  the server is the source of truth; the PWA mirrors some rules for offline
  feedback.
- Runs the background jobs: calendar sync, period evaluation, archive,
  milestones, weekly report, coins and streak freezes, exports, deletions,
  email.
- Integrates with Google Calendar (read-only) and Brevo (transactional email).

| Repository | Relationship |
|---|---|
| [`mikairo-front`](https://github.com/lumina-w/mikairo-front) | The PWA that consumes this API |
| [`mikairo-page`](https://github.com/lumina-w/mikairo-page) | The landing, which reads the public catalog |
| [`mikairo-docs`](https://github.com/lumina-w/mikairo-docs) | Product scope, rules, data model, the API contract and the user guides |

## Environments

| Environment | URL | Deployed from |
|---|---|---|
| `dev` | `http://mikairo-back.localhost:8000/api/v1` (workstation) | `dev` |
| `stg` | `https://stg.mikairo.co/api/v1` | `stg` |
| `prod` | `https://app.mikairo.co/api/v1` | `main` |

Hostnames and ports follow the
[Environment Standard](https://github.com/lumina-w/engineering-standards/blob/main/docs/engineering-standard/environment-standard.md).

## Stack

| Layer | Technology | Decision |
|---|---|---|
| Language | Python 3.12 | ADR 0012 |
| Framework | Django 5.2, Django REST Framework, drf-spectacular (schema checked against the contract) | ADR 0001, ADR 0012 |
| Database | PostgreSQL | ADR 0001 |
| Background jobs | Celery, Celery Beat (database scheduler), Redis broker and result backend | ADR 0004 |
| Auth | django-allauth headless (email + password, Google), Argon2id, session cookies `httpOnly` + CSRF | ADR 0010 |
| Email | Brevo through django-anymail | ADR 0006 |
| Calendar | Google Calendar API, read-only, behind a connector interface | ADR 0005 |
| i18n | Django translations, `es` and `en` | ADR 0008 |
| Runtime | Docker Compose on a Hostinger VPS behind Nginx and Cloudflare | ADR 0007 |

ADRs live in `mikairo-docs/docs/adr/`; the ones that affect this repository
are indexed in [`docs/adr/`](/docs/adr/README.md).

## Getting started

Prerequisites: Docker with Compose.

1. Clone the repository.
2. Copy `.env.example` to `.env`.
3. Run `docker compose up --build`. The local stack runs the `dev` image
   (dependencies installed at build, source mounted for live reload) and the
   API answers on `http://mikairo-back.localhost:8000/api/v1/health`.

Every command (tests, lint, types, security, run) is in
[`AGENTS.md`, Commands](/AGENTS.md#commands).

## Configuration

The full list, with example values, is in [`.env.example`](/.env.example);
names, purpose and which environments need each one are in
[`docs/environment.md`](/docs/environment.md).

## Architecture

One Django app per module, with business rules in `services/` and read
queries in `selectors/`; Celery tasks call the same services, and `core`
holds the shared building blocks. Details in
[docs/architecture.md](/docs/architecture.md).

## API

The approved contract lives in `mikairo-docs` and is copied into
[`contract/`](/contract/README.md). Each environment serves its reference at
`/api/v1/docs/` and `/api/v1/redoc/` to staff sessions only
([`docs/api.md`](/docs/api.md)).

## Deployment

A merge into `dev` updates the `dev` branch; the daily promotion into `stg`
builds and deploys staging (`cd-staging.yml`), and the owner's merge into
`main` deploys production (`cd-production.yml`). Runbook, backups and
restore: [`docs/deployment.md`](/docs/deployment.md).

## Documentation

- [docs/](/docs): architecture, API, environment, security, roadmap, ADR
  index and dated checkpoints.
- Product-wide documentation and user guides:
  [`mikairo-docs`](https://github.com/lumina-w/mikairo-docs). Product-wide
  values (name, domains, contact): `mikairo-docs/docs/VARIABLES.md`.

## Contributing

See [CONTRIBUTING.md](/CONTRIBUTING.md).

## Security

Report vulnerabilities privately as [SECURITY.md](/SECURITY.md) explains,
never in a public issue.

## License

Proprietary: all rights reserved by Lúmina W. See [LICENSE](/LICENSE).
