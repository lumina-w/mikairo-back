# Contributing to kairo-back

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

- Scope: the change stays inside the MVP (`kairo-docs/docs/product/mvp-scope.md`).
- Design first: endpoint, entity or rule changes are already in `kairo-docs`
  (`docs/api/openapi.yaml`, `docs/data-model/erd.md`,
  `docs/product/business-rules.md`).
- Isolation: every queryset scoped to the user; authentication and two-user
  isolation tests for every new endpoint.
- Language: English in code and docs; user-facing strings in `es` and `en`.
- Safety: no secrets, no real configuration values, no TerraCore code.
- Traceability: `CHANGELOG.md` entry under "Unreleased";
  `.claude/CHECKPOINT.md` overwritten.

## Definition of done

Documentation phase: every item of the review checklist holds and internal
links resolve. Build phase: `kairo-docs/docs/quality/definition-of-done.md`,
plus the backend commands (tests, ruff, black, Django check, migration check,
translations check, pip-audit) passing locally and in CI. The commands are
placeholders in `CLAUDE.md` until the project exists.

## Repository setup still pending

Verified on 09-11-2026: the repository has only the `main` branch and one
initial commit. To match the TerraCore repositories, the owner still has to:

1. Create the `dev` and `stg` branches and make `dev` the default branch.
2. Add the byte-identical shared workflow callers (`automerge-dev.yml`,
   `commit-lint.yml`, `pr-title.yml`, `validate-pr-base.yml`,
   `delete-merged-branches.yml`, `promote-dev-to-stg.yml`) pinned to
   `lumina-w/agents@v4`, plus `.github/dependabot.yml` for GitHub Actions.
3. Apply branch protection from `rules/flow.json` of `@lumina-w/dev-standards`
   (via the `repo-sync` workflow of `lumina-w/agents` or by hand).
4. Provide the secrets the callers need: `PROMOTE_TOKEN` (organization),
   `DEV_STANDARDS_DEPLOY_KEY` (per repo, read-only deploy key) and, once a CI
   workflow exists, `GITLEAKS_LICENSE` in the Actions and Dependabot stores.
5. Install `@lumina-w/dev-standards` with its `setup.sh` once the repository
   has a `package.json` for it (a Python repository needs one only for this
   package, as `terracore-back` does).
6. Add the CI caller of `shared-ci-django.yml` and the security audit callers
   when the Django project exists.

None of this is done in the documentation phase on purpose: the workflows are
added together with the branches they assume.
