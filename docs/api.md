# API

Last updated: 09-11-2026

The API contract of Kairo is designed and approved in `kairo-docs`, the single
source of truth (ADR 0012, contract first).

| Document | Location |
|---|---|
| Conventions (versioning `/api/v1/`, session auth and CSRF, pagination, RFC 9457 errors, rate limiting, idempotency) | [`kairo-docs/docs/api/README.md`](https://github.com/lumina-w/kairo-docs/blob/main/docs/api/README.md) |
| OpenAPI 3.1 contract | [`kairo-docs/docs/api/openapi.yaml`](https://github.com/lumina-w/kairo-docs/blob/main/docs/api/openapi.yaml) |
| Readable reference by resource | [`kairo-docs/docs/api/endpoints.md`](https://github.com/lumina-w/kairo-docs/blob/main/docs/api/endpoints.md) |
| Sync protocol | [`kairo-docs/docs/architecture/offline-sync.md`](https://github.com/lumina-w/kairo-docs/blob/main/docs/architecture/offline-sync.md) |

## The copy in this repository

`contract/openapi.yaml` is a byte-identical copy of the `kairo-docs` file,
checked by its `SHA256SUMS`. It exists so CI can test the contract without
access to another private repository. It is never edited here.

## Contract test

`backend/core/tests/test_contract.py` generates the schema with
drf-spectacular and compares it with the copy (`backend/core/contract.py`):

- every operation served (allauth headless excluded, it has its own
  specification) must exist in the contract with the same `operationId`,
  public or authenticated security, parameters, request body and 2xx
  responses (properties, required fields, types, enums, nullability);
- contract operations not served yet are reported as pending; with
  `CONTRACT_REQUIRE_COMPLETE=1` they fail, which the last MVP module turns on
  in CI.

The generated schema is never published: there is no schema or docs route.

## Rules for this repository

- An endpoint changes in `kairo-docs` first (`openapi.yaml`, `endpoints.md`),
  then the copy here is refreshed in the PR that implements it.
- Views declare their schema with `extend_schema` (operation id from the
  contract, request and response serializers, header parameters from
  `core/schema.py`).
- Every operation of the contract is implemented (94, plus the allauth
  headless endpoints). CI runs the contract test with
  `CONTRACT_REQUIRE_COMPLETE=1`, so a missing or changed operation fails the
  build.
- Where each group lives: `core` (`/health`, `/meta/enums`, `/auth/csrf`),
  `accounts` (`/me`, export), `categories`, `habits` (habits, reminders),
  `tracking` (logs, stats, history, `/today`, `/week`, `/calendar/*`,
  `/sync/*`), `integrations` (`/integrations/*`, `/calendar/series`,
  `/calendar/events`), `focus` (`/focus/*`), `gamification` (`/wallet`,
  `/store/*`, `/habits/{id}/streak-freeze`), `notifications`
  (`/notifications`, `/milestones`), `reports` (`/reports/weekly*`,
  `/dashboard/*`), `imports` (`/imports/*`).

## Sync specifics

- Writers of pulled rows hold a PostgreSQL advisory lock from their first
  `change_seq` to their commit, and `GET /sync/pull` and the push response
  cursor never pass the committed watermark
  (`kairo-docs/docs/adr/0013-serialized-change-seq-for-sync-pull.md`), so a
  slow writer is never skipped.
- `GET /sync/pull` reads every pulled table by `change_seq` and merges them.
  Soft deletes (`Category`, `Habit`, `HabitLog`, `FocusSession`) are sent as
  `op = delete`; hard deletes (`Reminder`, user `FocusPreset`,
  `PeriodResult`) leave a `core.SyncTombstone` row written by a `post_delete`
  signal. The cursor is opaque (sequence value and issue time); one older
  than `TOMBSTONE_RETENTION_DAYS` answers `410 sync_cursor_expired`.
- `POST /sync/push` validates each item with the same services as REST and
  keeps the device `updated_at` (clamped at 24 h ahead) for last-write-wins.
