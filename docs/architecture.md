# Backend architecture

Last updated: 10-11-2026

Backend view of the Mikairo architecture. The canonical documents are in
`mikairo-docs`: `docs/architecture/backend-modules.md` (apps and
responsibilities), `docs/architecture/overview.md`,
`docs/architecture/background-jobs.md`, `docs/architecture/offline-sync.md`,
`docs/architecture/calendar-integration.md`,
`docs/architecture/sessions-module.md`, `docs/data-model/erd.md` and ADR 0012.
This file adds the repository layout and the coding conventions; when the two
disagree, `mikairo-docs` wins and this file is fixed.

## Repository layout

```
mikairo-back/
  contract/            # byte-identical copy of the approved OpenAPI contract (docs/api.md)
  docker-compose.yml   # local stack: api, worker, beat, postgres, redis
  deploy/              # VPS stack (compose, nginx), deploy, backup, restore, certificate scripts (docs/deployment.md)
  pyproject.toml       # ruff, black, mypy, pytest, coverage, bandit configuration
  backend/
    Dockerfile         # multi-stage, non-root (uid 10001), healthcheck on /api/v1/health
    manage.py
    requirements/      # base.in/dev.in (direct pins) compiled to hashed base.txt/dev.txt
    config/            # settings (base, local, test, ci alias, production), urls, celery, wsgi, asgi
    core/              # shared building blocks (below), AuditLog, IdempotencyRecord, /health, /meta/enums
    accounts/          # User, DataExport, allauth adapters and signup form, /me, export, deletion
    categories/        # Category
    habits/            # Habit, HabitConfigVersion, Reminder; validation and R6 scheduling
    tracking/          # HabitLog, PeriodResult, Milestone; evaluation, logs, stats, Today/Week/Calendar, sync
    integrations/      # Google Calendar connection, sources, series, instances; OAuth with PKCE, sync
    focus/             # FocusPreset, FocusSession; preconditions (R15), midnight split (R16)
    gamification/      # CoinTransaction, StreakFreeze; coins per period (R18), freezes (R19)
    notifications/     # Notification; milestone, consolidation, calendar and report notices
    reports/           # WeeklyReport (R11) and the dashboard selectors
    imports/           # ImportJob; CSV template, validation, preview and confirm (R20)
    commercial/        # Internal commercial API for Lúmina OS (/internal/commercial/v1/)
    catalog/           # Public product catalog (/api/v1/public/*) and internal Lúmina OS management (/internal/catalog/v1/)
    locale/            # es, en (.po and compiled .mo)
    conftest.py        # shared pytest fixtures
  docs/
  .github/workflows/   # thin callers of lumina-w/agents plus the quality job
```

Every MVP app is built.

## Apps

| App | Owns | Business rules | Status |
|---|---|---|---|
| `core` | `AuditLog`, `IdempotencyRecord`, `SyncTombstone`, shared base classes | Conventions | Built |
| `accounts` | `User`, `DataExport` | R1, R12, privacy | Built |
| `categories` | `Category` | | Built |
| `habits` | `Habit`, `HabitConfigVersion`, `Reminder`, `HabitPause` | R2, R6, R7, R8, R14 | Built |
| `tracking` | `HabitLog`, `PeriodResult`, `Milestone`; aggregated views and sync | R1 to R5, R8, R9, R10, R13 | Built |
| `focus` | `FocusPreset`, `FocusSession` | R15, R16 | Built |
| `integrations` | `CalendarConnection`, `CalendarSource`, `CalendarEventSeries`, `CalendarEventInstance` | R14, R17 | Built |
| `gamification` | `CoinTransaction`, `StreakFreeze` | R18, R19 | Built |
| `notifications` | `Notification` | | Built |
| `reports` | `WeeklyReport`, dashboard selectors | R10, R11, R17 | Built |
| `imports` | `ImportJob` | R20 | Built |
| `commercial` | `CommercialEvent`, `CommercialTombstone`, `ActivityDaily`, `InternalAccessLog`; account lifecycle outbox from `User` signals, daily activity counts and the internal API `/internal/commercial/v1/` for Lúmina OS (plans from the catalog, one per paid interval; subscriptions and payments empty until Mikairo charges, `selectors/billing.py`), which serves account-level data only for accounts that accepted the policy version naming the purpose (`selectors/consent.py`) (contract in `contract/internal-commercial/`) | mikairo-docs ADR 0015 | Built, off by default |
| `catalog` | `ProductProfile`, `ProductTechnicalProfile` (status and technical map, `/internal/catalog/v1/technical`, ADR 0017), `CatalogFeature`, `CatalogPlan`, `CatalogPlanPrice`, `CatalogPlanFeature`, `CatalogFaq`, `CatalogIdempotencyRecord`, `CatalogChangeLog`; public read API `/api/v1/public/*` (ETag, bilingual) and internal Lúmina OS management `/internal/catalog/v1/` with debounced deploy-hook webhooks (`contract/catalog/v1/`) | ADR 0016, 0017 | Built (internal write off by default) |

## Layers

```mermaid
flowchart LR
    Request --> View[views.py<br/>permissions, user scope]
    View --> Serializer[serializers.py<br/>validation, field whitelist]
    View --> Service[services/<br/>business rules, transactions]
    Task[tasks.py<br/>Celery] --> Service
    Service --> Model[models.py]
    View --> Selector[selectors/<br/>read queries]
    Selector --> Model
```

- Views: DRF views and ViewSets; `extend_schema` with the contract's
  `operationId`; querysets through `core.permissions.OwnerScopedMixin`.
- Serializers: input validation and output shape; explicit `fields`, no
  `__all__`; server-computed fields read-only.
- Services: the only place with business rules and multi-model writes;
  transactions; raise `core.errors.ApiError` with a stable code.
- Selectors: read queries beyond a filtered queryset.
- Tasks: thin, idempotent wrappers that call services.

## Shared building blocks (`core`)

| Module | Use |
|---|---|
| `errors` | `ApiError(status, code, detail, errors=, extra=)`, `ErrorCode`, translated titles |
| `exceptions` | The one DRF exception handler: RFC 9457 `application/problem+json` |
| `authentication` | Session authentication with CSRF that answers 401 without a session |
| `permissions` | `IsOwner`, `OwnerScopedMixin` (another user's object is 404) |
| `pagination` | `PagePagination` (`page`, `page_size` max 100), `StandardCursorPagination` (`cursor`, `limit` max 200) |
| `throttling` | `anon`, `user` and per-view `throttle_scope` limits |
| `idempotency` | `@idempotent(scope)` for `Idempotency-Key` operations |
| `concurrency` | `ensure_not_stale` for `If-Unmodified-Since` and `updated_at` (409) |
| `audit` | `record(action, user=, request=)` with HMAC-hashed IP and user agent |
| `crypto` | MultiFernet `encrypt`, `decrypt`, `rotate` (`CALENDAR_TOKEN_KEYS`) |
| `registry` | Export sections, deletion hooks, purge hooks, daily cleaners, calendar link validator, session value provider |
| `logging` | JSON formatter and the scrubbing filter |
| `middleware` | Account locale, `Cache-Control: no-store`, admin CSP |
| `schema` | drf-spectacular extensions and shared header parameters |
| `contract` | Shape comparison used by the contract test |
| `services.api_reference` | The served OpenAPI reference (`/api/v1/schema/`, `/docs/`, `/redoc/`, staff only) built from `reference/openapi.yaml` |
| `enums` | Product-wide enumerations served by `/meta/enums` |
| `periods` | Period math (R2, R12): bounds, cut periods, week number, due days |
| `converters` | `isodate` URL converter (registered once in `config/urls.py`) |
| `time` | The user's local today, local midnight, ranges (R1) |
| `models.ChangeSeqModel` | `change_seq` from the `kairo_change_seq` sequence on every write (sync pull), under the writer lock of ADR 0013; bulk updates use `update_with_change_seq()`; `lock_change_seq()` goes first in a transaction that locks rows and then writes pulled rows; `committed_change_seq()` is the readers' watermark |

## Evaluation engine (`tracking/services/evaluation.py`)

- `evaluate_habit(habit)` recomputes every closed period from the logs and
  the configuration versions, then streaks (R5), the automatic archive (R8)
  and milestones (R9). It is idempotent: results only change when their
  values change, so `change_seq` and the signals move only on real changes.
- It runs after every log write (so retroactive edits are reflected at once)
  and in the hourly job (`tracking.tasks.enqueue_period_evaluations` at :05,
  one `evaluate_user_periods` per user whose local midnight passed).
- Closed periods keep their stored bounds (R12); new periods follow the
  current week start day and are cut where a configuration version begins
  (R6). The open period is never stored (`open_period_progress`).
- The weekly report is built by the Celery task
  `reports.tasks.generate_weekly_report(user_id, week_start)`, queued after
  the transaction commits: by the hourly job when the user's week closes, and
  again when a later edit changes a period of a reported week.
- Other modules subscribe to `tracking.signals` (`period_evaluated`,
  `habit_consolidated`, `milestone_achieved`, `milestone_revoked`,
  `user_evaluated`) and plug in through `core.registry` (calendar link
  validation, session values): `gamification` settles the coins of each
  evaluated period (idempotent keys, adjustments never below zero),
  `notifications` writes the notices, `reports` writes the weekly report
  after the user's week closes and regenerates it when a late edit changes
  one of its periods.

## Paused habits (`habits/services/pauses.py`, R8)

An archived habit with `keep_logging = false` is not evaluated and refuses
new logs and sessions (`422 habit_logging_off`, also per item in
`/sync/push`). The mikairo-docs ERD leaves the storage to this repository:

- `habits.HabitPause` keeps one row per paused range of a habit:
  `starts_on` (the local day the habit became archived with logging off) and
  `ends_on` (the local day it was unarchived or logging was turned back on,
  exclusive; null while the pause lasts). One open row per habit at most
  (`uniq_open_habit_pause`); a range is never empty (paused and resumed on
  the same day deletes the row).
- `sync_pause(habit)` opens or closes the row and runs from every path that
  changes the state: `archive_habit`, `unarchive_habit`, `update_habit` with
  `keep_logging`, and the automatic archive of R8 inside the evaluation.
- `evaluate_habit` skips a period when any of its due days falls in a paused
  range: no `PeriodResult`, no coins, the streak neither grows nor breaks.
  For a weekly or monthly habit the whole period that touches a pause is
  skipped, so a partial week never breaks the streak. Paused days inside a
  streak run do not count toward the milestone thresholds (R9). The ranges
  stay after the pause ends, so a later re-evaluation (a late log on a paused
  day) skips them too.
- The read models show paused days as `not_due`. The rows are internal: not
  serialized, not pulled, not exported; they cascade with the habit and the
  user.
- `ensure_logging_on(habit)` guards `create_log` and the focus session
  preconditions (R15, checked last). Edits and deletes of existing logs and
  sessions stay allowed.

## Read models of the views (`tracking/selectors/views.py`)

- One batched load per request (logs and stored results of the range;
  session values for calendar-linked time habits), then `day_status` per
  cell: `met`, `partial`, `missed`, `clean`, `relapse`, `protected`,
  `not_due`, `pending` for daily habits; `logged` and `empty` for weekly and
  monthly ones.
- `period_progress` gives the stored result of a closed period or the open
  progress, with `at_risk` (R10: elapsed share above
  `AT_RISK_ELAPSED_RATIO` without the minimum; a relapse in the last 7 days
  for a habit to quit).
- `daily_compliance` feeds `/calendar/month`, `/dashboard/heatmap` and
  `Today.week_days` (the seven days of the current week, same counts); the
  rate only counts closed days, protected days count as met.
- `/today` lists active habits only: archived habits never appear (R8).
- Dashboard counts (`reports/selectors/dashboard.py`) follow
  `/habits/{id}/stats`: closed periods starting in the range plus the open
  one once it meets the minimum.

## Conventions

- Python 3.12, `snake_case`, English everywhere, type hints (mypy with
  django-stubs).
- UUID primary keys; `created_at`, `updated_at` on every model. `HabitLog` and
  `FocusSession` take the client UUID as primary key.
- Dates: instants in UTC; `local_date` where the rules need the user's day
  (R1); never "today" without the user's timezone.
- `Decimal` for quantities (`DecimalField(10, 2)`), never floats.
- Migrations with descriptive names; backward compatible for one release.
- `logger.exception` in every `except` that does not re-raise.
- Every user-facing string through `gettext`; machine values untranslated.
- Settings from the environment only (`docs/environment.md`); the product name
  from `APP_NAME`.
- Dependencies: direct pins in `backend/requirements/base.in` and `dev.in`, compiled by pip-tools into fully pinned, hashed `base.txt` and `dev.txt`. They install only when the image is built (`deps` and `dev` stages of `backend/Dockerfile`), never at container start.

## What is not built here in the MVP

Server push, PDF reports, any calendar write, Microsoft Calendar, Google Fit,
billing and plans. They are listed only in `mikairo-docs/docs/roadmap.md`.
