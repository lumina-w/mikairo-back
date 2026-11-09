# Backend architecture

Last updated: 09-11-2026

Backend view of the Kairo architecture. The canonical documents are in
`kairo-docs`: `docs/architecture/backend-modules.md` (apps and
responsibilities), `docs/architecture/overview.md`,
`docs/architecture/background-jobs.md`, `docs/architecture/offline-sync.md`,
`docs/architecture/calendar-integration.md`,
`docs/architecture/sessions-module.md`, `docs/data-model/erd.md` and ADR 0012.
This file adds the repository layout and the coding conventions; when the two
disagree, `kairo-docs` wins and this file is fixed.

## Repository layout

```
kairo-back/
  contract/            # byte-identical copy of the approved OpenAPI contract (docs/api.md)
  docker-compose.yml   # local stack: api, worker, beat, postgres, redis
  pyproject.toml       # ruff, black, mypy, pytest, coverage, bandit configuration
  backend/
    Dockerfile         # multi-stage, non-root (uid 10001), healthcheck on /api/v1/health
    manage.py
    requirements/      # base.txt (image), dev.txt (tooling and tests)
    config/            # settings (base, local, test, ci alias, production), urls, celery, wsgi, asgi
    core/              # shared building blocks (below), AuditLog, IdempotencyRecord, /health, /meta/enums
    accounts/          # User, DataExport, allauth adapters and signup form, /me, export, deletion
    categories/        # Category
    habits/            # Habit, HabitConfigVersion, Reminder; validation and R6 scheduling
    tracking/          # HabitLog, PeriodResult, Milestone; evaluation engine, logs, stats, history
    locale/            # es, en (.po and compiled .mo)
    conftest.py        # shared pytest fixtures
  docs/
  .github/workflows/   # thin callers of lumina-w/agents plus the quality job
```

Built so far: `core`, `accounts`, `categories`, `habits` and `tracking`. Each
next module adds its app (`focus`, `integrations`, `gamification`,
`notifications`, `reports`, `imports`) in its own PR, in the order of
`kairo-docs/docs/ROADMAP.md`.

## Apps

| App | Owns | Business rules | Status |
|---|---|---|---|
| `core` | `AuditLog`, `IdempotencyRecord`, shared base classes | Conventions | Built |
| `accounts` | `User`, `DataExport` | R1, R12, privacy | Built |
| `categories` | `Category` | | Built |
| `habits` | `Habit`, `HabitConfigVersion`, `Reminder` | R2, R6, R7, R8, R14 | Built |
| `tracking` | `HabitLog`, `PeriodResult`, `Milestone`; aggregated views and sync come next | R1 to R5, R8, R9, R10, R13 | Built (evaluation, logs, stats, history) |
| `focus` | `FocusPreset`, `FocusSession` | R15, R16 | Pending |
| `integrations` | `CalendarConnection`, `CalendarSource`, `CalendarEventSeries`, `CalendarEventInstance` | R14, R17 | Pending |
| `gamification` | `CoinTransaction`, `StreakFreeze` | R18, R19 | Pending |
| `notifications` | `Notification` | | Pending |
| `reports` | `WeeklyReport`, dashboard selectors | R10, R11, R17 | Pending |
| `imports` | `ImportJob` | R20 | Pending |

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
| `registry` | Export sections, deletion hooks, purge hooks, daily cleaners |
| `logging` | JSON formatter and the scrubbing filter |
| `middleware` | Account locale, `Cache-Control: no-store`, admin CSP |
| `schema` | drf-spectacular extensions and shared header parameters |
| `contract` | Shape comparison used by the contract test |
| `enums` | Product-wide enumerations served by `/meta/enums` |
| `periods` | Period math (R2, R12): bounds, cut periods, week number, due days |
| `time` | The user's local today, local midnight, ranges (R1) |
| `models.ChangeSeqModel` | `change_seq` from the `kairo_change_seq` sequence on every write (sync pull); bulk updates use `NextChangeSeq()` |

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
- Other modules subscribe to `tracking.signals` (`period_evaluated`,
  `habit_consolidated`, `milestone_achieved`, `milestone_revoked`) and plug
  in through `core.registry` (calendar link validation, session values).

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
- Dependencies pinned in `backend/requirements/base.txt` and `dev.txt`.

## What is not built here in the MVP

Server push, PDF reports, any calendar write, Microsoft Calendar, Google Fit,
billing and plans. They are listed only in `kairo-docs/docs/ROADMAP.md`.
