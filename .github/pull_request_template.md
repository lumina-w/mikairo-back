<!--
PR title: Conventional Commits with a mandatory scope, in English, at most 72
characters, no em dash. PRs into dev are merged with a merge commit whose
message carries the title. Example: feat(api): add habit log upsert by client id
-->

## What

<!-- One paragraph: what this changes, in plain terms. -->

## Why

<!-- The problem or the gap. Link the issue if there is one. -->

## Test plan

- [ ] <command actually run> - <result>

## Not verified

<!-- What this PR does not prove. Delete only if genuinely nothing. -->

## Checklist

- [ ] MVP only; design updated in `mikairo-docs` first when an endpoint, entity or rule changed
- [ ] Every new query scoped to the user; auth and two-user isolation tests added
- [ ] User-facing strings in `es` and `en`
- [ ] No secrets or real values; new env vars in `docs/environment.md` and `.env.example`
- [ ] Docs, `CHANGELOG.md` and `.claude/CHECKPOINT.md` updated
