# Backend architecture

Last updated: 09-11-2026

Backend view of the Kairo architecture. The canonical documents are in
`kairo-docs`: `docs/architecture/backend-modules.md` (apps and
responsibilities), `docs/architecture/overview.md` (C4),
`docs/architecture/background-jobs.md`, `docs/architecture/offline-sync.md`,
`docs/architecture/calendar-integration.md`,
`docs/architecture/sessions-module.md` and `docs/data-model/erd.md`. This file
adds the repository layout and the coding conventions; when the two disagree,
`kairo-docs` wins and this file is fixed.

Nothing here exists yet.

## Planned repository layout

```
kairo-back/
  backend/
    config/            # settings (base, local, test, staging, production), urls, celery, asgi/wsgi
    core/              # base model, user-scoped queryset mixin, exception handler, pagination, throttles, crypto, audit
    accounts/          # User, allauth adapters, export and deletion
    categories/
    habits/            # Habit, Reminder, HabitPeriodEvaluation
    logs/              # HabitLog
    sessions/          # FocusPreset, FocusSession
    integrations/
      calendar/        # CalendarConnection, CalendarEventCache, providers/google_calendar.py
    gamification/      # CoinTransaction, StreakFreeze, Milestone
    reports/           # WeeklyReport, week header, dashboard selectors
    notifications/     # Notice
    sync/              # /sync/ push and pull
    imports/           # CSV template and import
    locale/            # es, en
  docs/
  ops/                 # backup and restore scripts (build phase)
  .github/workflows/   # thin callers of lumina-w/agents (build phase)
```

## Apps

| App | Owns | Business rules |
|---|---|---|
| `core` | `AuditEvent`, shared base classes | Conventions |
| `accounts` | `User`, `DataExport`, `AccountDeletionRequest` | R1, R12, privacy |
| `categories` | `Category` | MVP item 2 |
| `habits` | `Habit`, `Reminder`, `HabitPeriodEvaluation` | R2, R3, R5 to R8, R14 |
| `logs` | `HabitLog` | R3, R4, R13, R17 |
| `sessions` | `FocusPreset`, `FocusSession` | R15, R16 |
| `integrations/calendar` | `CalendarConnection`, `CalendarEventCache` | R14 |
| `gamification` | `CoinTransaction`, `StreakFreeze`, `Milestone` | R9, R18, R19 |
| `reports` | `WeeklyReport` | R10, R11, R12 |
| `notifications` | `Notice` | MVP items 3, 6, 7 |
| `sync` | none | R13 |
| `imports` | `ImportJob` | R20 |

## Layers

```mermaid
flowchart LR
    Request --> View[views.py<br/>ViewSet, permissions, user scope]
    View --> Serializer[serializers.py<br/>validation, field whitelist]
    View --> Service[services.py<br/>business rules, transactions]
    Task[tasks.py<br/>Celery] --> Service
    Service --> Model[models.py]
    View --> Selector[selectors.py<br/>read queries for dashboards]
    Selector --> Model
```

- Views: DRF ViewSets with routers; no function-based views unless justified.
  Every ViewSet's `get_queryset` starts from the user-scoped manager.
- Serializers: input validation and output shape; explicit `fields`, no
  `__all__`; server-computed fields read-only.
- Services: the only place with business rules and multi-model writes;
  wrapped in transactions; named after the rule they implement when it helps
  (`evaluate_period`, `apply_streak_freeze`).
- Tasks: thin wrappers that call services; idempotent.

## Conventions

- Python naming in `snake_case`; English everywhere.
- UUID primary keys; `created_at`, `updated_at` on every model; `client_id`
  on client-created models with a unique constraint `(user, client_id)`.
- Dates: store instants in UTC; store `local_date` where the rules need the
  user's day (R1); never call "today" without the user's timezone.
- Decimals for quantities (`DecimalField(10, 2)`), never floats.
- Migrations with descriptive names; backward compatible for one release.
- Errors: one exception handler producing RFC 9457 problem details;
  `logger.exception` in every `except` that does not re-raise.
- Translations: every user-facing string through `gettext`; machine values
  untranslated.
- Settings from the environment only (`docs/environment.md`); the product name
  from `APP_NAME`.
- Dependencies in one manifest (`requirements/base.txt` plus environment
  overlays), pinned.

## What is not built here in the MVP

Server push, PDF reports, any calendar write, Microsoft Calendar, Google Fit,
billing and plans. They are listed only in `kairo-docs/docs/ROADMAP.md`.
