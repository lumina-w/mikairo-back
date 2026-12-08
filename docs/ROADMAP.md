# Roadmap (mikairo-back)

Last updated: 10-11-2026

> **No Phase 2 work starts until every MVP item is complete.**

Backend part of the roadmap. The full roadmap, with Phase 2, Phase 3+ and the
backlog of ideas, is
[`mikairo-docs/docs/ROADMAP.md`](https://github.com/lumina-w/mikairo-docs/blob/main/docs/ROADMAP.md);
this file only lists what changes in this repository and never adds items of
its own.

## Contents

<!-- toc -->
- [MVP (backend deliverables)](#mvp-backend-deliverables)
- [Phase 2 and later](#phase-2-and-later)
- [Engineering standards adoption (audit 2026-12-07)](#engineering-standards-adoption-audit-2026-12-07)
  - [1. Agent and git flow text](#1-agent-and-git-flow-text)
  - [2. Enforcement layers](#2-enforcement-layers)
  - [3. Path standard](#3-path-standard)
  - [4. Pull request flow into dev (wiring)](#4-pull-request-flow-into-dev-wiring)
  - [5. Promotion and release](#5-promotion-and-release)
  - [6. Delivery](#6-delivery)
  - [7. Container dependencies](#7-container-dependencies)
  - [8. AI agents](#8-ai-agents)
  - [10. Environment and API reference](#10-environment-and-api-reference)
  - [Documentation standard](#documentation-standard)
  - [Settings and metadata](#settings-and-metadata)
  - [Security testing (App)](#security-testing-app)
<!-- tocstop -->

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

## Engineering standards adoption (audit 2026-12-07)

Read-only audit of this repository against engineering-standards v1.14.1, taken on 2026-12-08 (UTC). Each item is a gap to close, normally through the repository's `Adopt engineering-standards` issue. Branch protection details (reviews, admins, push allowlist) could not be read and are not listed.

### 1. Agent and git flow text

- [ ] `CLAUDE.md` imports only `@.claude/shared-git-flow.md` (line 159); no `@AGENTS.md`, no `@.agents/agent-standard.md` - add both imports.
- [ ] Formatters: no Prettier; `.pre-commit-config.yaml` runs `end-of-file-fixer` and `trailing-whitespace` with no `exclude` for `.agents/` - exclude `^\.agents/`.

### 2. Enforcement layers

- [ ] Layer 1: no root `package.json` and no `.devcontainer/install-standards.sh`; `.pre-commit-config.yaml` only has ruff/black/bandit - add the dev container installer.
- [ ] Layer 2: `.claude/settings.json` registers only SessionStart/PreCompact/SessionEnd checkpoint hooks, none of `guard_protected_commit.sh`, `guard_branch_scoped_git.sh`, `guard_merge_confirmation.sh` - run `setup.sh --claude`.
- [ ] Layer 3 code owner review off on dev (consequence of CODEOWNERS, see section 4). Other protection fields not verifiable (403).

### 3. Path standard

- [ ] No `shared-no-parent-paths.yml` caller - add a `paths` job and make it required.
- [ ] `pyproject.toml` has no `ban-relative-imports = "all"` / `TID252`; 224 relative imports in `backend/` (excluding migrations), e.g. `backend/tracking/services/export.py:3 from ..models import` - enable TID252 and rewrite.

### 4. Pull request flow into dev (wiring)

- [ ] Both pass `dev-standards-ref: v0.6.0`, whose scope list lacks `release` - move to the current tag.
- [ ] `validate-pr-base.yml` types `[opened, edited, synchronize, reopened]`, no `auto_merge_enabled` - add it.
- [ ] `.github/CODEOWNERS` is `* @wavival`, not the template - copy `templates/codeowners/CODEOWNERS` unchanged.

### 5. Promotion and release

- [ ] `promote-dev-to-stg` fails on every scheduled run since 12-05 (47555339243, 47686503998, 47947048243); last success 12-04 (47402407191). Run 47947048243: "Promotion PR #104 left open", failing check `review / Claude Code Review`. stg/main still hold 13 `lumina-w/agents@v4` refs - make Claude Code Review skip `lumina-w-automerge` promotion PRs (or fix its permission), then let promotion run.
- [ ] No `release.yml` calling `shared-release-flow.yml` with `RELEASE_APP_PRIVATE_KEY`; no tags, no releases (`GET /tags` empty) - add the caller from `docs/shared-workflows.md`.

### 6. Delivery

- [ ] No `images` job calling `shared-release-image-tags.yml` (v1.13.0 Adoption) - add it with the release caller.
- [ ] Staging deploy is off: run 47693960565 "Deploy to stg skipped: VPS_DEPLOY_ENABLED is not true"; gate variable is `VPS_DEPLOY_ENABLED`, not `DEPLOY_ENABLED_STG`/`DEPLOY_ENABLED_PROD` - enable staging (production already deploys).

### 7. Container dependencies

- [ ] Python installs with `pip` from `backend/requirements/{base,dev}.txt` (pip-tools hashes); no `uv.lock` - move to `pyproject.toml` + `uv.lock` + `uv sync --frozen`.
- [ ] `backend/.dockerignore` does not exclude `.env*` (nor `.git`, `.venv`) - add them.
- [ ] Python version duplicated: Dockerfile `FROM python:3.15-slim@...` hard-coded, `.python-version` = `3.12`, CI `python-version: '3.12'` - pass `ARG PYTHON_VERSION` via `python-version-file: .python-version`.
- [ ] Host installs in workflows: `deploy-scripts` job `sudo apt-get install age shellcheck postgresql-client`; `claude.yml`/`qa.yml` `install_command: pip install -r backend/requirements/dev.txt` - run them in the dev image.
- [ ] No `.devcontainer/devcontainer.json` - add one attached to the compose `dev` service.

### 8. AI agents

- [ ] Adoption issue #93 open with sections v1.3.0, 1.4.0, 1.6.0, 1.7.0, 1.9.0, 1.12.0, 1.13.0, 1.14.0, none applied; dev agent run 47931557803 failed ("121 turns, exceeding the configured maximum of 80"); draft PRs #97, #87, #77 stuck since 12-07 - finish or close them and re-run the agent per section.

### 10. Environment and API reference

- [ ] Local hostnames: `.env.example` uses `mikairo-back.localhost` / `mikairo-front.localhost`, standard pattern is `api.mikairo.localhost` / `app.mikairo.localhost`; DB comment uses `localhost:5432` instead of `55400` - align with `rules/environments.json`.
- [ ] Committed contract is `contract/openapi.yaml` (hand-written, contract-first), not a generated root `openapi.yaml` checked against `spectacular --file -` - align with API reference section 2/5.

### Documentation standard

- [ ] `docs/runbooks/` missing (required for backend; `docs_check.py` error) - move `docs/deployment.md` procedures into runbooks.
- [ ] README opens with `# mikairo-back`, not `# Mi Kairo Backend`, does not repeat the GitHub description, has no badges and not the template sections - rewrite from `templates/docs/README.md`.
- [ ] Markdown files without a generated table of contents (README, AGENTS, CLAUDE, CONTRIBUTING, SECURITY, PR template, `docs/*`) - run `docs_toc.py --fix`.
- [ ] AGENTS.md lacks the template sections (Commands, Architecture map, Conventions, Testing, Constraints, Related repositories); commands live in `CLAUDE.md ## Commands` (line 93); CLAUDE.md has no Critical section - restructure per templates.
- [ ] SECURITY.md has only "Reporting", "Scope of this repository", "Principles"; no advisory URL, Supported versions, response times, Safe harbor; offers an email channel - use the template.
- [ ] CONTRIBUTING.md has no template "Branches and commits" section (v1.7.0 Adoption) - copy it.
- [ ] LICENSE is a custom text naming "Lúmina W S.A.S.", not `templates/docs/licenses/PROPRIETARY` ("Lúmina W") - replace.
- [ ] No `shared-docs-check.yml` caller (v1.2.0 Adoption), so no `enforce: true` - add and make required.

### Settings and metadata

- [ ] Website does not respond (drift issue #58: "https://app.mikairo.co/api does not respond") - publish it.

### Security testing (App)

- [ ] gitleaks runs only on `pull_request` (standard: every PR and push) - add push.
- [ ] `pip-audit`/`bandit` only on PRs to dev/stg/main, no weekly schedule - add Monday 06:00 UTC.
- [ ] No `shared-dast-zap.yml` caller (baseline after staging deploy, full weekly against staging), no `DAST_AUTH_*` test account - add (staging deploy must be on first).
