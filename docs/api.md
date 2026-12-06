# API

Last updated: 10-11-2026

The API contract of Mikairo is designed and approved in `mikairo-docs`, the single
source of truth (ADR 0012, contract first).

| Document | Location |
|---|---|
| Conventions (versioning `/api/v1/`, session auth and CSRF, pagination, RFC 9457 errors, rate limiting, idempotency) | [`mikairo-docs/docs/api/README.md`](https://github.com/lumina-w/mikairo-docs/blob/main/docs/api/README.md) |
| OpenAPI 3.1 contract | [`mikairo-docs/docs/api/openapi.yaml`](https://github.com/lumina-w/mikairo-docs/blob/main/docs/api/openapi.yaml) |
| Readable reference by resource | [`mikairo-docs/docs/api/endpoints.md`](https://github.com/lumina-w/mikairo-docs/blob/main/docs/api/endpoints.md) |
| Sync protocol | [`mikairo-docs/docs/architecture/offline-sync.md`](https://github.com/lumina-w/mikairo-docs/blob/main/docs/architecture/offline-sync.md) |

## The copy in this repository

`contract/openapi.yaml` is a byte-identical copy of the `mikairo-docs` file,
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

## Served reference (Lúmina W developers only)

The approved contract is served as the API reference on the app domain of
every environment (`stg` included, never on a landing):

| Route | What |
|---|---|
| `/api/v1/schema/` | The contract as YAML (`Accept: application/json` for JSON) |
| `/api/v1/docs/` | Swagger UI |
| `/api/v1/redoc/` | ReDoc |

- Access: a Django session of an `is_staff` user (`IsAdminUser`, session
  authentication set on the views). Anonymous answers `401`, a non-staff user
  `403`. A developer signs in to the PWA with a staff account (or through the
  admin over the SSH tunnel) and opens the route on the same host.
- Source: `backend/core/reference/openapi.yaml`, a byte-identical copy of
  `contract/openapi.yaml` (the image is built from `backend/`, so `contract/`
  is not in it; `core/tests/test_api_reference.py` fails when the two
  differ). The contract is served instead of the drf-spectacular output
  because it is the approved, complete reference, the allauth headless
  endpoints included. `core/services/api_reference.py` replaces `servers`
  with the current host (so "Try it out" never leaves the environment) and
  drops any `/internal/` path.
- Swagger UI and ReDoc assets come from `drf-spectacular-sidecar` under
  `/static/`; no CDN and no remote font. Swagger UI loads its init script
  from a separate request (no inline script).
- The generated drf-spectacular schema is still never published; it only
  feeds the contract test.

## Rules for this repository

- An endpoint changes in `mikairo-docs` first (`openapi.yaml`, `endpoints.md`),
  then the copy here is refreshed in the PR that implements it.
- Views declare their schema with `extend_schema` (operation id from the
  contract, request and response serializers, header parameters from
  `core/schema.py`).
- Every operation of the contract is implemented (97, plus the allauth
  headless endpoints). CI runs the contract test with
  `CONTRACT_REQUIRE_COMPLETE=1`, so a missing or changed operation fails the
  build.
- Where each group lives: `core` (`/health`, `/meta/enums`, `/auth/csrf`),
  `accounts` (`/me`, export, `/auth/restore`), `categories`, `habits` (habits, reminders),
  `tracking` (logs, stats, history, `/today`, `/week`, `/calendar/*`,
  `/sync/*`), `integrations` (`/integrations/*`, `/calendar/series`,
  `/calendar/events`), `focus` (`/focus/*`), `gamification` (`/wallet`,
  `/store/*`, `/habits/{id}/streak-freeze`), `notifications`
  (`/notifications`, `/milestones`), `reports` (`/reports/weekly*`,
  `/dashboard/*`), `imports` (`/imports/*`).

## Cancelling an account deletion

Owner decision of 10-11-2026, contract of `mikairo-docs` branch
`docs/deletion-cancel-and-consent`:

- `accounts/adapters.py::AccountAdapter.pre_login` runs after allauth has
  verified the password or the Google identity. For an account inside its
  grace period (`is_active = false`, `purge_after` in the future) it stores
  the pending restore (`accounts/services/restoration.py::offer_restore`) and
  raises `ImmediateHttpResponse`: a `409 account_pending_deletion` problem
  with `purge_after` on the password login, a redirect to the `callback_url`
  with `error=account_pending_deletion` on the Google callback. Any other
  inactive account keeps allauth's inactive answer.
- `accounts/views.py::AccountRestoreView` serves `/auth/restore` (public,
  throttle scope `account_restore`, CSRF checked explicitly on `POST` and
  `DELETE` with `core.authentication.enforce_csrf`): `GET` the purge date,
  `POST` restore and sign in (answers `User`), `DELETE` keep the deletion.
  Every failure answers `410 account_restore_unavailable`.

## Design gaps of 10-11-2026

The contract of `mikairo-docs` PR 18 (owner decisions on the design gaps) is
served: `Wallet` and `Enums.gamification.streak_freeze_max_available`
(`freeze_limit_reached`), `User.onboarding_completed_at` with
`UserUpdate.onboarding_completed`, `User.notify_focus_phase_end` and
`notify_weekly_report`, the new `CategoryColor` palette, `Habit`
`checkin_labels`, `quick_adds` and `keep_logging` (`habit_logging_off` on
logs, sessions and sync push), `Enums.limits.checkin_label_max` and
`quick_adds_max`, `Enums.privacy_policy_version`, `Today.week_days`,
`CalendarSource.events_this_week` and the weekly report `best_streak`,
`days_due` and `days_met`.

## Sync specifics

- Writers of pulled rows hold a PostgreSQL advisory lock from their first
  `change_seq` to their commit, and `GET /sync/pull` and the push response
  cursor never pass the committed watermark
  (`mikairo-docs/docs/adr/0013-serialized-change-seq-for-sync-pull.md`), so a
  slow writer is never skipped.
- `GET /sync/pull` reads every pulled table by `change_seq` and merges them.
  Soft deletes (`Category`, `Habit`, `HabitLog`, `FocusSession`) are sent as
  `op = delete`; hard deletes (`Reminder`, user `FocusPreset`,
  `PeriodResult`) leave a `core.SyncTombstone` row written by a `post_delete`
  signal. The cursor is opaque (sequence value and issue time); one older
  than `TOMBSTONE_RETENTION_DAYS` answers `410 sync_cursor_expired`.
- `POST /sync/push` validates each item with the same services as REST and
  keeps the device `updated_at` (clamped at 24 h ahead) for last-write-wins.
  A new log or session for an archived habit with `keep_logging = false` is
  `rejected` with `habit_logging_off` (R8).
