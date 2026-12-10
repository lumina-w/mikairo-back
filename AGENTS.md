# AGENTS.md

Rules for any coding agent that edits `mikairo-back`. `CLAUDE.md` holds the same
rules for Claude Code; if the two ever differ, `CLAUDE.md` wins and this file
is fixed in the same change.

## Mandatory standard

Before any change, read `.agents/agent-standard.md` and follow it. It is the
Lúmina W agent standard, a byte-for-byte copy of `docs/agent-standard.md` in
`lumina-w/engineering-standards`: branches, commits, verification, collision
checks, pull requests, merging limits and documentation. Never edit the copy
here; change the canonical file and recopy it. This file adds only what is
specific to this repository and wins over the standard where they overlap.

## Scope

The Django REST API and Celery jobs of Mikairo. Status: build phase (opened
09-11-2026), contract first: `contract/openapi.yaml` is the approved contract
and `core/tests/test_contract.py` checks the served schema against it.

## Before any change

Read `mikairo-docs/docs/VARIABLES.md`, `mikairo-docs/docs/product/mvp-scope.md`,
`mikairo-docs/docs/product/business-rules.md`,
`mikairo-docs/docs/architecture/backend-modules.md`,
`mikairo-docs/docs/data-model/erd.md`, `mikairo-docs/docs/api/openapi.yaml`,
`mikairo-docs/docs/security/security-requirements.md`, then this repository's
`docs/` and latest checkpoint.

## Task workflow

1. Read the full task and identify the app and files it touches.
2. Check the rule ids (R1 to R20) and security requirements (SR-n) involved.
3. Update the design in `mikairo-docs` first when an endpoint, entity or rule
   changes.
4. Implement, test, commit, push the task branch, open a PR against `dev`.
5. Report the result or the blocker.

## Rules

1. MVP only; non-MVP ideas go to `mikairo-docs/docs/roadmap.md`.
2. English in everything committed; user-facing strings translated to `es`
   and `en`; no em dashes, no emojis.
3. Every query scoped to the authenticated user; 404 across users; no `user`
   from the payload; serializers whitelist fields; tokens encrypted and never
   logged.
4. Business rules in each app's `services/`, read queries in `selectors/`;
   thin views and serializers; UUID primary keys; descriptive migration
   names; RFC 9457 errors through `core.errors.ApiError`.
5. Product name from `APP_NAME`, never hardcoded.
6. No secrets or real values; environment variables documented in
   `docs/environment.md` and `.env.example` (names and descriptions only).
7. Every new endpoint ships with an authentication test, a two-user
   isolation test (another user's object answers 404) and passes the
   contract test. Done criteria and commands: `CLAUDE.md`.
8. Conventional Commits with a mandatory scope, branch
   `<type>/<short-kebab-case-description>` from `dev`, one PR per task into
   `dev`. Full flow: `.claude/shared-git-flow.md`.
9. Never push to `dev`, `stg` or `main`, never merge, never force push.

## When to ask instead of assuming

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
