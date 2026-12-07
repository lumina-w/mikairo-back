# Contributing to mikairo-back

## Contents

<!-- toc -->
- [Before you start](#before-you-start)
- [Setup](#setup)
- [Branches and commits](#branches-and-commits)
  - [Branch names](#branch-names)
  - [Commit messages](#commit-messages)
- [Making a change](#making-a-change)
- [Checks a pull request needs](#checks-a-pull-request-needs)
- [Review](#review)
- [Repository setup](#repository-setup)
<!-- tocstop -->

## Before you start

Every contributor, person or AI agent, follows the
[agent standard](/.agents/agent-standard.md) and the
[git flow](/.claude/shared-git-flow.md) of this repository. They cover
branches, commits, pull requests, verification and merging; this file only
adds what is specific here.

## Setup

What a new contributor needs beyond the README's Getting started:

- Read access to `mikairo-docs`: the contract, scope and business rules live
  there ([`AGENTS.md`, Read before acting](/AGENTS.md#read-before-acting)).
- Local git hooks, once per clone (layer 1 git hooks and layer 2 Claude Code
  adapters of `@lumina-w/dev-standards`; the symlinks are gitignored):
  `bash <path to a dev-standards checkout>/setup.sh --manager=none`.
- `.commitlintrc.json` extends `@lumina-w/dev-standards/commitlint`, the same
  single line every Lúmina W repository carries.

## Branches and commits

The values below come from `rules/flow.json` (`branch_naming`) and
`rules/commit-format.env` in `lumina-w/engineering-standards`, which the hooks
and CI enforce. A test there keeps this table identical to them.

### Branch names

Format: `<type>/<short-kebab-case-description>`, or
`<type>/<TICKET-123>-<description>` with a ticket.

| Type | Use it for |
|---|---|
| `feature` | A new capability (`feat` is accepted too) |
| `fix` | A bug fix |
| `chore` | Maintenance with no behaviour change |
| `refactor` | Restructuring code without changing behaviour |
| `docs` | Documentation only |
| `test` | Tests only |
| `security` | A security fix or hardening |

- One task, one branch, one pull request.
- Never a `claude/` prefix or any tool's auto-generated name.
- Exempt: `renovate/*` and `dependabot/*`, opened by bots.

### Commit messages

Format: `<type>(<scope>): <imperative description>`

| Rule | Value |
|---|---|
| Scope | Mandatory, from the list below |
| Header length | 72 characters at most (a trailing ` (#<number>)` does not count) |
| Description | Imperative, lowercase after `: `, no trailing period, no em dash |
| Body | Optional: why the change exists, not what the diff does |
| Breaking change | `!` after the scope and a `BREAKING CHANGE:` footer |

| Type | Use it for |
|---|---|
| `feat` | A new feature |
| `fix` | A bug fix |
| `docs` | Documentation only |
| `style` | Formatting with no logic change |
| `refactor` | Code change that neither fixes nor adds |
| `perf` | A performance improvement |
| `test` | Adding or fixing tests |
| `build` | Build system, packaging or dependency tooling |
| `ci` | CI configuration and workflows |
| `chore` | Maintenance that fits no other type |
| `revert` | Reverting an earlier commit |

| Scope | Area |
|---|---|
| `api` | API endpoints and contracts |
| `ui` | User interface |
| `db` | Database, models and migrations |
| `auth` | Authentication and authorization |
| `ci` | CI pipelines |
| `deploy` | Deployment and infrastructure |
| `docs` | Documentation |
| `config` | Configuration and rules |
| `tests` | Test suites and fixtures |
| `security` | Security controls |
| `deps` | Dependencies |
| `core` | Core domain logic |
| `seo` | Search engine optimization |
| `a11y` | Accessibility |
| `billing` | Billing and payments |
| `release` | Versions and releases |

Examples: `feat(auth): add password reset endpoint`,
`fix(ui): keep the toast above open dialogs`.

The pull request title uses the same format; it becomes the merge commit's
message.

## Making a change

1. Branch from `dev`, named as above.
2. Make the change with its test, and update any doc it makes false. An
   endpoint, entity or rule change lands in `mikairo-docs` first.
3. Commit in the format above.
4. Run the checks below, then open the pull request into `dev` with the body
   of `.github/pull_request_template.md` (`## What`, `## Why`,
   `## Test plan`, `## Not verified`).

The exact commands are in [`AGENTS.md`, Commands](/AGENTS.md#commands). The
merge into `dev` is automatic once the required checks are green
(`automerge-dev.yml`).

## Checks a pull request needs

`ci.yml` runs them on every pull request, inside the `dev` image of
`backend/Dockerfile`.

| Check | What it verifies |
|---|---|
| `validate-base / PR base must follow dev -> stg -> main` | The base and head follow the flow |
| `pr-title / PR title (Conventional Commits)` | The PR title format |
| `ci / Lint & test (pytest)` | ruff, black, Django check and pending migrations (shared-ci-django) |
| `ci / Docker build (backend)` | The runtime image builds from `docker-compose.yml` |
| `ci / gate` | Every `ci` job passed |
| `Types, Redis tests and coverage` | mypy, pytest with PostgreSQL and Redis, the contract test and the coverage gate |
| `audit / pip-audit`, `audit / bandit` | Vulnerable dependencies and insecure code |
| `gitleaks / Secret scan (gitleaks)` | No secret in the diff |

`ci.yml` also runs `deploy-scripts` (shellcheck, `docker compose config`,
deploy, backup and restore tests). The repository is public for now (owner
decision of 06-12-2026) and every job runs on `ubuntu-latest`, as the runner
standard of `lumina-w/engineering-standards` requires; when it goes private
again, the Docker jobs move back to `[self-hosted, image, mikairo]` and the
rest to `[self-hosted, build, mikairo]`. Deploy jobs run on `mikairo-vps`.

## Review

- Code owners from `.github/CODEOWNERS`; a change to `.github/workflows/`
  waits for the owner's approval.
- Checklist for every PR:
  - Scope: the change stays inside the MVP
    (`mikairo-docs/docs/product/mvp-scope.md`).
  - Design first: endpoint, entity or rule changes are already in
    `mikairo-docs` (`docs/api/openapi.yaml`, `docs/data-model/erd.md`,
    `docs/product/business-rules.md`).
  - Isolation: every queryset scoped to the user; authentication and
    two-user isolation tests for every new endpoint.
  - Language: English in code and docs; user-facing strings in `es` and
    `en`.
  - Safety: no secrets, no real configuration values, no TerraCore code.
  - Traceability: `CHANGELOG.md` entry under "Unreleased";
    `.claude/CHECKPOINT.md` overwritten.

## Repository setup

Done on 09-11-2026:

- Branches `dev` and `stg` created from `main`.
- The shared flow callers (`automerge-dev.yml`, `commit-lint.yml`,
  `pr-title.yml`, `validate-pr-base.yml`, `delete-merged-branches.yml`,
  `promote-dev-to-stg.yml`) copied byte-identical from the other Lúmina W
  repos.
- `ci.yml` calls `shared-ci-django.yml` (`ci`),
  `shared-security-audit-python.yml` (`audit`) and `shared-gitleaks.yml`
  (`gitleaks`) and runs the `quality` job.

Pending, in GitHub settings (needs admin rights):

1. Apply branch protection from `rules/flow.json` of `@lumina-w/dev-standards`
   (by the `repo-sync` workflow, or by hand), with the checks above as
   required on `dev`, `stg` and `main`.
2. Secrets: `AUTOMERGE_APP_PRIVATE_KEY` and the `AUTOMERGE_APP_CLIENT_ID`
   variable of the `lumina-w-automerge` App (organization),
   `GITLEAKS_LICENSE` (Actions store).
3. When the repository is private again, give it access to the runner group
   `mikairo-build` (`["self-hosted", "build", "mikairo"]` and
   `["self-hosted", "image", "mikairo"]`).
