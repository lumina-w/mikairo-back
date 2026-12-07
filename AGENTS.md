# AGENTS.md: mikairo-back

Instructions for any AI coding agent working in this repository. What goes in
each section is in the Documentation Standard of `lumina-w/engineering-standards`
(`docs/engineering-standard/documentation-standard.md`, "AGENTS.md").

## Contents

<!-- toc -->
- [Mandatory standard](#mandatory-standard)
- [Project](#project)
- [Commands](#commands)
- [Architecture map](#architecture-map)
- [Conventions](#conventions)
  - [Read before acting](#read-before-acting)
  - [Rules](#rules)
  - [When to ask instead of assuming](#when-to-ask-instead-of-assuming)
- [Testing](#testing)
  - [Done criteria](#done-criteria)
- [Constraints](#constraints)
- [Related repositories](#related-repositories)
<!-- tocstop -->

## Mandatory standard

Before any change, read `.agents/agent-standard.md` and follow it. It is the
Lúmina W agent standard, a byte-for-byte copy of `docs/agent-standard.md` in
`lumina-w/engineering-standards`: branches, commits, verification, collision
checks, pull requests, merging limits and documentation. Never edit the copy
here; change the canonical file and recopy it. This file adds only what is
specific to this repository and wins over the standard where they overlap.

The git flow of this repo is in `.claude/shared-git-flow.md`.

## Project

The Django REST API and Celery jobs of Mi Kairo, a habit tracking PWA by
Lúmina W; a Backend repository. Build phase, opened by the owner on
09-11-2026 with the approved API contract (`contract/openapi.yaml`, ADR 0012
in `mikairo-docs`).

- Every MVP module of the API is built (`core`, `accounts`, `categories`,
  `habits`, `tracking`, `integrations`, `focus`, `gamification`,
  `notifications`, `reports`, `imports`) and every contract operation is
  served; CI runs the contract test with `CONTRACT_REQUIRE_COMPLETE=1`.
- The `commercial` app (MVP item 16, ADR 0015) serves the internal API for
  Lúmina OS under `/internal/commercial/v1/` (off unless
  `INTERNAL_COMMERCIAL_API_ENABLED`), checked against
  `contract/internal-commercial/v1/openapi.yaml`.
- The `catalog` app (ADR 0016) serves the public product catalog under
  `/api/v1/public/*` and the internal management API under
  `/internal/catalog/v1/` (off unless `INTERNAL_CATALOG_API_ENABLED`), checked
  against `contract/catalog/v1/openapi.yaml` (initial data:
  `python manage.py seed_catalog`). Its `/technical` resource (ADR 0017)
  holds the commercial status and technical map Lúmina OS edits, and
  `/internal/commercial/v1/profile` is built from it, never from env vars.
- Deployment, backup and restore scripts live in `deploy/` (runbook:
  [`docs/deployment.md`](/docs/deployment.md)).
- Still open: the GitHub settings listed in
  [`docs/ROADMAP.md`](/docs/ROADMAP.md).

## Commands

Dependencies are installed once, when the image is built: the `dev` stage of
`backend/Dockerfile` holds every runtime dependency and tool. Run each
command inside it from the repo root,
`docker compose run --rm -w /workspace api <command>`, which is the image CI
uses. Without Docker, a virtualenv with
`pip install --require-hashes -r backend/requirements/dev.txt` works the same.
Tests need PostgreSQL in `DATABASE_URL` and `DJANGO_SETTINGS_MODULE` as noted.
This table is the only place the commands are written.

| Task | Command |
|---|---|
| Install | `docker compose build` (the `dev` image; again after a lockfile change) |
| Test (full suite) | `python -m pytest -q` (settings `config.settings.test`; `REDIS_URL` enables the Redis tests) |
| Coverage gate | `python -m pytest --cov -q && coverage report --include='backend/*/services/*,backend/*/selectors/*' --fail-under=85` |
| Typecheck | `DJANGO_SETTINGS_MODULE=config.settings.test mypy backend` |
| Lint | `ruff check .` |
| Format | `black --check .` (`black .` to write) |
| Django system check | `cd backend && python manage.py check` |
| Pending migrations | `cd backend && python manage.py makemigrations --check --dry-run` |
| Translations | `cd backend && python manage.py makemessages -l es -l en --ignore=".venv/*"` then `compilemessages`; the `.mo` files are committed |
| Security | `bandit -q -r backend --exclude '*/tests/*,*/migrations/*,*/conftest.py'` and `pip-audit -r backend/requirements/base.txt` |
| Build | `docker compose -f docker-compose.yml build` (the runtime image) |
| Run locally | `cp .env.example .env && docker compose up --build` (the `dev` image with the repo mounted, API at `http://mikairo-back.localhost:8000`; `docker-compose.override.yml`) |
| Deploy scripts | `shellcheck -x --source-path=SCRIPTDIR deploy/scripts/*.sh deploy/tests/run.sh deploy/tests/fake-docker` and `PGHOST=... PGPORT=... PGUSER=... PGPASSWORD=... deploy/tests/run.sh` (local PostgreSQL, no Docker daemon) |
| Tables of contents | `python3 <engineering-standards>/scripts/docs_toc.py --fix` |

Dependencies: edit the direct pins in `backend/requirements/base.in`
(runtime) or `dev.in` (tooling), then regenerate the hashed lockfiles with
pip-tools on Python 3.12, from `backend/requirements/`:

1. `pip-compile --generate-hashes --allow-unsafe --strip-extras -o base.txt base.in`
2. `pip-compile --generate-hashes --allow-unsafe --strip-extras -c base.txt -o dev.txt dev.in`
3. Commit both `.in` and `.txt` files.

## Architecture map

| Folder | What lives there |
|---|---|
| `backend/config/` | Django project: settings per environment, URLs, Celery app, ASGI and WSGI |
| `backend/core/` | Shared building blocks: errors, permissions, pagination, idempotency, concurrency, audit, crypto, registry, the contract test and its reference schema |
| `backend/<app>/` | One Django app per module (`accounts`, `categories`, `habits`, `tracking`, `integrations`, `focus`, `gamification`, `notifications`, `reports`, `imports`, `commercial`, `catalog`), each with `services/` and `selectors/` |
| `backend/locale/` | `es` and `en` translations |
| `backend/requirements/` | Direct pins (`.in`) and hashed lockfiles (`.txt`) |
| `contract/` | Byte-identical copies of the approved OpenAPI contracts, with `SHA256SUMS` |
| `deploy/` | Compose stack for the VPS, Nginx, deploy, backup and restore scripts and their tests |
| `docs/` | Backend documentation, ADR index and dated checkpoints |
| `.github/workflows/` | CI, CD, the shared flow callers and the dev and QA agents |

Details in [docs/architecture.md](/docs/architecture.md).

## Conventions

What is specific to this repository; the standards cover the rest.

### Read before acting

1. `mikairo-docs/docs/VARIABLES.md`: product-wide values, the `APP_NAME` rule.
2. `mikairo-docs/docs/product/mvp-scope.md` and
   `mikairo-docs/docs/product/business-rules.md`: scope and rules (R1 to R20).
3. `mikairo-docs/docs/architecture/backend-modules.md`,
   `mikairo-docs/docs/data-model/erd.md`, `mikairo-docs/docs/api/README.md`
   and `mikairo-docs/docs/api/openapi.yaml`.
4. `mikairo-docs/docs/security/security-requirements.md` (SR-1 to SR-26) and
   `mikairo-docs/docs/security/threat-model.md`.
5. This repository's `docs/architecture.md`, `docs/environment.md`,
   `docs/security.md` and the latest `docs/checkpoints/` file.

### Rules

- **MVP only.** Nothing outside `mikairo-docs/docs/product/mvp-scope.md`. No
  Phase 2 work (push from server, PDF reports, garden, AI chatbot, Google Fit,
  Microsoft Calendar, `.xlsx` import, projects and tasks) and no placeholder
  code for it. Non-MVP ideas go to `mikairo-docs/docs/ROADMAP.md`.
- **Language.** User-facing text (validation messages, problem details,
  emails, milestone and report text) goes through Django translations in `es`
  and `en`. Dates in documentation are `DD-MM-YYYY`.
- **Security first.** Every queryset is scoped to `request.user`; an object
  of another user answers 404. `user` never comes from the request body.
  Serializers whitelist writable fields. OAuth tokens are encrypted at rest
  and never serialized or logged.
- **Design before code.** A new or changed endpoint updates
  `mikairo-docs/docs/api/openapi.yaml` and `endpoints.md` first, then the copy
  in `contract/` (byte-identical, `SHA256SUMS`) and its twin
  `backend/core/reference/openapi.yaml`. `core/tests/test_contract.py` fails
  when the served schema differs from it.
- **API reference.** `/api/v1/schema/`, `/api/v1/docs/` (Swagger UI) and
  `/api/v1/redoc/` serve that contract to `is_staff` sessions only, assets
  self-hosted by `drf-spectacular-sidecar`, never an `/internal/` path
  ([`docs/api.md`](/docs/api.md)).
- **Layers.** Business rules in each app's `services/` package, read queries
  beyond a filtered queryset in `selectors/`; views and serializers stay thin;
  Celery tasks call services. UUID primary keys, descriptive migration names.
- **Shared building blocks** live in `core`: `errors.ApiError` and its codes,
  `permissions.OwnerScopedMixin`, the pagination classes,
  `idempotency.idempotent`, `concurrency.ensure_not_stale`, `audit.record`,
  `crypto` (MultiFernet) and `registry` (export sections, deletion and purge
  hooks, cleaners). A new app uses them instead of its own versions.
- **Errors** are RFC 9457 problem details through one exception handler.
- **The product name** comes from the `APP_NAME` setting; never hardcode it.
- **Configuration.** Environment variables are documented in
  [`docs/environment.md`](/docs/environment.md) and `.env.example` (names and
  descriptions only).

### When to ask instead of assuming

- The change affects more than one app or another repository.
- A migrated model would change.
- A permission, isolation or token handling rule is ambiguous.
- A new dependency is needed.
- The expected behavior is not documented in `mikairo-docs`.

```
BLOCKED: <task>
REASON: <what is missing or ambiguous>
NEED: <the decision or data required>
```

## Testing

- pytest with `pytest-django`, settings `config.settings.test`; each app
  keeps its tests in its own `tests/` package, shared fixtures in
  `backend/conftest.py`.
- Tests need PostgreSQL (`DATABASE_URL`); the Redis tests run only when
  `REDIS_URL` is set. CI runs both as services.
- `core/tests/test_contract.py` checks the served schema against
  `contract/`; CI sets `CONTRACT_REQUIRE_COMPLETE=1`.
- Every new endpoint ships with an authentication test and a two-user
  isolation test (another user's object answers 404).
- The coverage gate is 85% over `services/` and `selectors/`.
- One test: `python -m pytest -q backend/<app>/tests/<file>.py::<test>`.

### Done criteria

`mikairo-docs/docs/quality/definition-of-done.md`, "For application code":
tests, coverage gate, ruff, black, mypy, check, migrations and bandit green
locally, the contract test green, and this file, `docs/` and `.env.example`
updated when the change touches dependencies, models, endpoints, settings or
CI.

## Constraints

- Language of end-user-facing text: Spanish (`es`) and English (`en`),
  through Django translations.
- Never write frontend assets, landing content or product-wide
  documentation: they belong to `mikairo-front`, `mikairo-page` and
  `mikairo-docs`.
- Never create an endpoint without user scoping: it leaks another user's
  data.
- Never write business logic in views or serializers: services are the one
  place Celery tasks and views share.
- Never run deploy or restore scripts against a non-local environment: they
  change live data.
- Never commit `.env` or real values: the repository is public.
- Never start Phase 2 work: the MVP scope is closed.
- Never copy TerraCore code or content: it belongs to another product.
- Never push to `dev`, `stg` or `main`, merge or force push: the git flow
  only admits PRs.

## Related repositories

| Repository | What crosses between them |
|---|---|
| `mikairo-docs` | Product scope, business rules, data model and the API contract copied into `contract/` |
| `mikairo-front` | The PWA that consumes `/api/v1/` on the same origin |
| `mikairo-page` | The landing, which reads the public catalog under `/api/v1/public/` |
| `luminaw-os` | Lúmina OS, which calls `/internal/commercial/v1/` and `/internal/catalog/v1/` |
| `engineering-standards` | Shared CI and CD workflows, the agent standard and the documentation standard |
| `agents` | The dev and QA agent workflows (`claude.yml`, `qa.yml`) |
