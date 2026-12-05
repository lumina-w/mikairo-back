# Contributing to mikairo-back

This repository follows the Lúmina W standard shared by the TerraCore
repositories: the git flow, commit format and PR rules come from
`@lumina-w/dev-standards`, and CI checks run through the reusable workflows of
`lumina-w/agents`. Full text of the flow: `.claude/shared-git-flow.md`.

## Branches

- Flow `dev -> stg -> main`. Every task starts from an up-to-date `dev` on a
  branch named `<type>/<short-kebab-case-description>`, with type `feat`,
  `fix`, `chore`, `refactor`, `docs`, `test` or `security`.
- Nobody pushes to `dev`, `stg` or `main`. Promotion is PR-only, one stage at a
  time: `dev -> stg` (daily, automatic) and `stg -> main` (by the owner, by
  hand).
- One branch and one PR per task.

## Commits

Conventional Commits, in English, scope mandatory, lowercase after the colon,
no trailing period, at most 72 characters, no em dash:

```
<type>(<scope>): <imperative summary>
```

- Types: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`,
  `ci`, `chore`, `revert`.
- Scopes: `api`, `ui`, `db`, `auth`, `ci`, `deploy`, `docs`, `config`,
  `tests`, `security`, `deps`, `core`, `seo`, `a11y`, `billing`.

Typical scopes here: `api`, `db`, `auth`, `core`, `security`, `tests`,
`deploy`, `config`, `deps`, `docs`.
`.commitlintrc.json` extends `@lumina-w/dev-standards/commitlint`, the same
single line the TerraCore repositories carry.

## Pull requests

- Base `dev`, not a draft when ready, title in the commit format above (the PR
  is squash-merged, so the title is the commit that lands on `dev`).
- Body in English with `## What`, `## Why`, `## Test plan` and
  `## Not verified` (`.github/pull_request_template.md`). Tick only what was
  actually run.
- Merge into `dev` is automatic once the required checks are green
  (`automerge-dev.yml`). Nobody merges into `dev` by hand.

## Review checklist

- Scope: the change stays inside the MVP (`mikairo-docs/docs/product/mvp-scope.md`).
- Design first: endpoint, entity or rule changes are already in `mikairo-docs`
  (`docs/api/openapi.yaml`, `docs/data-model/erd.md`,
  `docs/product/business-rules.md`).
- Isolation: every queryset scoped to the user; authentication and two-user
  isolation tests for every new endpoint.
- Language: English in code and docs; user-facing strings in `es` and `en`.
- Safety: no secrets, no real configuration values, no TerraCore code.
- Traceability: `CHANGELOG.md` entry under "Unreleased";
  `.claude/CHECKPOINT.md` overwritten.

## Definition of done

`mikairo-docs/docs/quality/definition-of-done.md`, plus the backend commands of
`CLAUDE.md` ("Commands": tests with the coverage gate, ruff, black, mypy,
Django check, migration check, bandit, pip-audit) passing locally and in CI,
and the contract test green.

## Repository setup

Done on 09-11-2026:

- Branches `dev` and `stg` created from `main`.
- The six shared flow callers (`automerge-dev.yml`, `commit-lint.yml`,
  `pr-title.yml`, `validate-pr-base.yml`, `delete-merged-branches.yml`,
  `promote-dev-to-stg.yml`) copied byte-identical from the other Lúmina W
  repos, pinned to `lumina-w/agents@v4` and to `dev-standards-ref: v0.6.0`.
- `ci.yml` with the gitleaks job, and `dependabot.yml` for GitHub Actions.
- `.commitlintrc.json` extending `@lumina-w/dev-standards/commitlint` and
  `.claude/shared-git-flow.md` copied from `@lumina-w/dev-standards`.

Local hooks, once per clone (layer 1 git hooks and layer 2 Claude Code
adapters of `@lumina-w/dev-standards`; the symlinks are gitignored):

```sh
bash <path to a dev-standards checkout>/setup.sh --manager=none
```

Pending, in GitHub settings (needs admin rights):

1. Make `dev` the default branch, so Dependabot PRs and the scheduled
   workflows (`promote-dev-to-stg.yml`, `delete-merged-branches.yml`) run from
   it.
2. Turn on "Allow auto-merge" and "Automatically delete head branches".
3. Apply branch protection from `rules/flow.json` of `@lumina-w/dev-standards`
   (by the `repo-sync` workflow of `lumina-w/agents`, or by hand).
4. Secrets: `PROMOTE_TOKEN` (organization), `DEV_STANDARDS_DEPLOY_KEY` (a
   read-only deploy key of `dev-standards`, in the Actions and Dependabot
   stores), `GITLEAKS_LICENSE` (Actions and Dependabot stores).
5. Give this repository access to the runner group `mikairo-build`, which
   holds the build runners (`["self-hosted", "build", "mikairo"]`) and the
   image runners (`["self-hosted", "image", "mikairo"]`).

Done with the application code (09-11-2026): `ci.yml` calls
`shared-ci-django.yml` (`ci`) and `shared-security-audit-python.yml`
(`audit`) and runs the `quality` job; `dependabot.yml` covers pip and the
Docker base image.

6. Required checks for branch protection on `dev`, `stg` and `main`:
   `validate-base / PR base must follow dev -> stg -> main`, `ci / gate`,
   `ci / Lint & test (pytest)`, `ci / Docker build (backend)`,
   `Types, Redis tests and coverage`, `audit / pip-audit`, `audit / bandit`,
   `gitleaks / Secret scan (gitleaks)`, `pr-title / PR title (Conventional Commits)`.
