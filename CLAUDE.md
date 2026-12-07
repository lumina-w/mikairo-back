# CLAUDE.md

Guidance for Claude Code when working in `mikairo-back`, the Django API of
Mikairo by Lúmina W. `AGENTS.md` carries the same rules in a
generic form for other agents; the two never contradict each other. This file
wins over `~/.claude/CLAUDE.md` where they overlap.

## Status

Build phase, opened by the owner on 09-11-2026 with the approved API contract
(`contract/openapi.yaml`, ADR 0012 in `mikairo-docs`). Every MVP module of the
API is built (`core`, `accounts`, `categories`, `habits`, `tracking`,
`integrations`, `focus`, `gamification`, `notifications`, `reports`,
`imports`) and every contract operation is served; CI runs the contract test
with `CONTRACT_REQUIRE_COMPLETE=1`. Deployment, backup and restore scripts
live in `deploy/` and the CD workflows in `.github/workflows/cd-*.yml` and
`deploy-vps.yml` (runbook: `docs/deployment.md`). The `commercial` app
(MVP item 16, ADR 0015 in `mikairo-docs`) serves the internal API for
Lúmina OS under `/internal/commercial/v1/` (off unless
`INTERNAL_COMMERCIAL_API_ENABLED`), checked against
`contract/internal-commercial/v1/openapi.yaml` (from `dev-standards`). The
`catalog` app (ADR 0016) serves the public product catalog under
`/api/v1/public/*` and the internal Lúmina OS management API under
`/internal/catalog/v1/` (off unless `INTERNAL_CATALOG_API_ENABLED`), checked
against `contract/catalog/v1/openapi.yaml` (initial data via
`python manage.py seed_catalog`). Its `/technical` resource (ADR 0017) holds
the commercial status and technical map Lúmina OS edits, and
`/internal/commercial/v1/profile` is built from it, never from env vars. Still open: the GitHub
settings listed in `docs/ROADMAP.md`.

## Read before acting

First `.agents/agent-standard.md`, the Lúmina W agent standard (a
byte-for-byte copy of `docs/agent-standard.md` in
`lumina-w/engineering-standards`, never edited here). This file wins over it
where they overlap. Then:

1. `mikairo-docs/docs/VARIABLES.md`: product-wide values, the `APP_NAME` rule.
2. `mikairo-docs/docs/product/mvp-scope.md` and
   `mikairo-docs/docs/product/business-rules.md`: scope and rules (R1 to R20).
3. `mikairo-docs/docs/architecture/backend-modules.md`,
   `mikairo-docs/docs/data-model/erd.md`, `mikairo-docs/docs/api/README.md` and
   `mikairo-docs/docs/api/openapi.yaml`.
4. `mikairo-docs/docs/security/security-requirements.md` (SR-1 to SR-26) and
   `mikairo-docs/docs/security/threat-model.md`.
5. This repository's `docs/architecture.md`, `docs/environment.md`,
   `docs/security.md` and the latest `docs/checkpoints/` file.

## Scope

- Django project, apps, Celery tasks, the implementation of the OpenAPI design,
  Docker files of the API stack, deploy scripts.
- Never: frontend assets, landing content, product-wide documentation (that is
  `mikairo-docs`).

## Rules

- **MVP only.** Nothing outside `mikairo-docs/docs/product/mvp-scope.md`. No
  Phase 2 work (push from server, PDF reports, garden, AI chatbot, Google Fit,
  Microsoft Calendar, `.xlsx` import, projects and tasks) and no placeholder
  code for it.
- **English only** in code, comments, docs, commits and PRs. User-facing text
  (validation messages, problem details, emails, milestone and report text)
  goes through Django translations in `es` and `en`.
- **Security first.** Every queryset is scoped to `request.user`; an object of
  another user answers 404. `user` never comes from the request body.
  Serializers whitelist writable fields. OAuth tokens are encrypted at rest
  and never serialized or logged. No secret in code; environment variables
  only.
- **Design before code.** A new or changed endpoint updates
  `mikairo-docs/docs/api/openapi.yaml` and `endpoints.md` first, then the copy in
  `contract/` (byte-identical, `SHA256SUMS`) and its twin
  `backend/core/reference/openapi.yaml`. `core/tests/test_contract.py`
  fails when the served schema differs from it.
- **API reference.** `/api/v1/schema/`, `/api/v1/docs/` (Swagger UI) and
  `/api/v1/redoc/` serve that contract to `is_staff` sessions only, assets
  self-hosted by `drf-spectacular-sidecar`, never an `/internal/` path
  (`docs/api.md`).
- **Layers.** Business rules in each app's `services/` package, read queries
  beyond a filtered queryset in `selectors/`; views and serializers stay thin;
  Celery tasks call services. UUID primary keys, descriptive migration names.
- **Shared building blocks** live in `core`: `errors.ApiError` and its codes,
  `permissions.OwnerScopedMixin`, the pagination classes, `idempotency.idempotent`,
  `concurrency.ensure_not_stale`, `audit.record`, `crypto` (MultiFernet) and
  `registry` (export sections, deletion and purge hooks, cleaners). A new app
  uses them instead of its own versions.
- **Errors** are RFC 9457 problem details through one exception handler.
- **The product name** comes from the `APP_NAME` setting; never hardcode
  "Mikairo".
- **Conventional Commits** with a mandatory scope; no em dashes; dates
  `DD-MM-YYYY` in documentation.

## Commands

Dependencies are installed once, when the image is built (container
dependencies standard): the `dev` stage of `backend/Dockerfile` holds every
runtime dependency and tool. Run the commands below inside it from the repo
root, `docker compose run --rm -w /workspace api <command>`, which is the
image CI uses. Without Docker, a virtualenv with
`pip install --require-hashes -r backend/requirements/dev.txt` works the same.
Tests need PostgreSQL in `DATABASE_URL` and `DJANGO_SETTINGS_MODULE` as noted.

Dependencies: edit the direct pins in `backend/requirements/base.in` (runtime)
or `dev.in` (tooling), then regenerate the hashed lockfiles with pip-tools on
Python 3.12, `pip-compile --generate-hashes --allow-unsafe --strip-extras
-o base.txt base.in` and `pip-compile --generate-hashes --allow-unsafe
--strip-extras -c base.txt -o dev.txt dev.in` (from `backend/requirements/`).
Commit both `.in` and `.txt` files.

| What | Command |
|---|---|
| Tests | `python -m pytest -q` (settings `config.settings.test`; `REDIS_URL` enables the Redis tests) |
| Coverage gate | `python -m pytest --cov -q && coverage report --include='backend/*/services/*,backend/*/selectors/*' --fail-under=85` |
| Lint | `ruff check .` |
| Format check | `black --check .` |
| Types | `DJANGO_SETTINGS_MODULE=config.settings.test mypy backend` |
| Django system check | `cd backend && python manage.py check` |
| Pending migrations | `cd backend && python manage.py makemigrations --check --dry-run` |
| Translations | `cd backend && python manage.py makemessages -l es -l en --ignore=".venv/*"` then `compilemessages`; the `.mo` files are committed |
| Security | `bandit -q -r backend --exclude '*/tests/*,*/migrations/*,*/conftest.py'` and `pip-audit -r backend/requirements/base.txt` |
| Local stack | `cp .env.example .env && docker compose up --build` (the `dev` image with the repo mounted and API at `http://mikairo-back.localhost:8000`; `docker-compose.override.yml`). After a lockfile change, `--build` again |
| Deploy scripts | `shellcheck -x --source-path=SCRIPTDIR deploy/scripts/*.sh deploy/tests/run.sh deploy/tests/fake-docker` and `PGHOST=... PGPORT=... PGUSER=... PGPASSWORD=... deploy/tests/run.sh` (local PostgreSQL, no Docker daemon) |

CI (`.github/workflows/ci.yml`), with nothing installed on the runner: `ci`
(shared-ci-django with `test-image-target: dev`: ruff, black, check and
migrations inside the `dev` image, a build of the runtime image from
`docker-compose.yml`, `ci / gate`), `quality` (mypy, pytest with PostgreSQL
and Redis services and the coverage gate, inside the same `dev` image), `deploy-scripts` (shellcheck,
`docker compose config`, deploy, backup and restore tests), `audit`
(pip-audit and bandit, blocking) and `gitleaks`. CD: `cd-staging.yml` (push
to `stg`) and `cd-production.yml` (push to `main`) publish the image through
`shared-cd-docker-publish.yml` and deploy it with `deploy-vps.yml`. Since 2026-12-06 the repo is public for a while (owner decision, until the runner standard work is done) and every job runs on `ubuntu-latest`, as `docs/runner-standard.md` in `lumina-w/engineering-standards` requires for public repos. When it goes private again, jobs that need Docker (`ci` image jobs, `quality`, `deploy-scripts`, the image publish, and the dev and QA agents) go back to the Mikairo image runner `[self-hosted, image, mikairo]` and everything else to the build runner `[self-hosted, build, mikairo]`. Deploy jobs run on `mikairo-vps`.
`qa.yml` runs the QA agent (`lumina-w/agents` `qa-agent.yml`) when an issue gets `testing-qa-ready`: it validates what is on `dev`, closes the issue when it passes and files a `bug` + `dev-ft-ready` issue when it fails. `claude.yml` runs the dev agent (`lumina-w/agents` `dev-agent.yml`): an issue labeled `dev-ft-ready` or `dev-ft-small` becomes a PR against `dev`, `@claude` on a PR asks it to iterate, and a failed CI on its own PR (label `dev-agent`) triggers up to two fix rounds. It may only run the done-criteria commands of this file.

## Working here

**Allowed without asking:** reading files, `git status`, `git log`,
`git diff`, `git branch -a`, and the commands above.

**Never do:** push to `dev`, `stg` or `main`; merge; commit `.env` or real
values; run deploy or restore scripts against a non-local environment; create
endpoints without user scoping; write business logic in views or serializers;
start Phase 2 work; copy TerraCore code or content.

## Done criteria

`mikairo-docs/docs/quality/definition-of-done.md`, "For application code": the
commands above green locally (tests, coverage gate, ruff, black, mypy, check,
migrations, bandit), the contract test green, and this file, `docs/` and
`.env.example` updated when the change touches dependencies, models,
endpoints, settings or CI.

## Git

### Shared git flow

<!-- shared-git-flow:start -->

@.claude/shared-git-flow.md

<!-- shared-git-flow:end -->

`.commitlintrc.json` extends `@lumina-w/dev-standards/commitlint` and the
shared flow callers of `lumina-w/agents` live in `.github/workflows/`,
byte-identical to the other Lúmina W repos. Local hooks: run
`bash <path to dev-standards>/setup.sh` once per clone. GitHub settings that
are still pending: `CONTRIBUTING.md`.
