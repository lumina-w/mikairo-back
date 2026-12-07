# CLAUDE.md: mikairo-back

@AGENTS.md

@.agents/agent-standard.md

### Critical

- Every queryset is scoped to `request.user`; an object of another user
  answers 404 and `user` never comes from the request body
  ([`docs/security.md`](/docs/security.md)).
- OAuth tokens are encrypted at rest with `core.crypto` and never serialized
  or logged ([`docs/security.md`](/docs/security.md)).
- No secret or real value in code or commits; never commit or read `.env`
  files ([`docs/environment.md`](/docs/environment.md)).
- A new or changed endpoint changes `mikairo-docs/docs/api/openapi.yaml`
  first, then `contract/` and `backend/core/reference/openapi.yaml`; the
  contract test fails otherwise ([`docs/api.md`](/docs/api.md)).
- The `/internal/` APIs stay off unless `INTERNAL_COMMERCIAL_API_ENABLED` or
  `INTERNAL_CATALOG_API_ENABLED` is set, and the API reference never serves
  an `/internal/` path ([`docs/environment.md`](/docs/environment.md),
  [`docs/api.md`](/docs/api.md)).
- Never run deploy or restore scripts against a non-local environment
  ([`docs/deployment.md`](/docs/deployment.md)).
- MVP only: no Phase 2 work and no placeholder code for it
  (`mikairo-docs/docs/product/mvp-scope.md`).

### Claude Code

- `.claude/settings.json`: a `SessionStart` hook prints
  `.claude/CHECKPOINT.md`; `PreCompact` and `SessionEnd` hooks remind to run
  `/checkpoint`.
- `/checkpoint` (`.claude/commands/checkpoint.md`): overwrites
  `.claude/CHECKPOINT.md` and, when the state changed, adds a dated file in
  `docs/checkpoints/`.

### Shared git flow

<!-- shared-git-flow:start -->

@.claude/shared-git-flow.md

<!-- shared-git-flow:end -->
