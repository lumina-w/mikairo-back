# 0016. Public product catalog API with internal Lúmina OS management

- Status: Accepted (owner decision, 02-12-2026)
- Date: 02-12-2026
- Scope: `mikairo-back` (reference pattern for other Lúmina W products such as TerraCore and okroot)

## Context

Mikairo has four repositories: the Django backend (`mikairo-back`), the React
PWA (`mikairo-front`), the public Astro landing (`mikairo-page`) and the public
Astro product guide (`mikairo-docs`). Today, `mikairo-page` and `mikairo-docs`
do not call any API: shared product facts (availability status, plans, pricing,
feature catalog, value proposition, FAQs and public gamification parameters)
are duplicated manually across repositories.

At the same time, Lúmina W operates multiple products and uses Lúmina OS as its
internal back-office. Product managers need to update public product
information (plans, prices, launch offers, feature availability, announcements
and FAQs) from Lúmina OS without making code changes or deploying static sites
by hand, while keeping each product autonomous and resilient.

The existing internal commercial API (`/internal/commercial/v1/`, ADR 0015)
serves a different purpose: it is a read-only machine-to-machine feed of
accounts, lifecycle events and daily activity from Mikairo to Lúmina OS. It is
never exposed to the public internet and does not serve marketing or product
guide data.

## Decision

`mikairo-back` owns a dedicated **Product Catalog API** (new `catalog` Django
app) with a strict separation between **public read** and **internal write**,
using resource-oriented endpoints and PostgreSQL storage.

### 1. Architecture and boundaries

```mermaid
flowchart LR
    OS["Lúmina OS (Back-office)"] -->|"Private network + JWT (CRUD)"| Internal["/internal/catalog/v1/*"]
    Admin["Django Admin (fallback, SSH/private)"] --> DB[(PostgreSQL)]
    Internal --> Services["catalog/services/"]
    Services --> DB
    Services -->|"on commit (Celery)"| Hook["Vercel Deploy Hooks"]
    Hook -->|"rebuild SSG"| Page["mikairo-page (Vercel)"]
    Hook -->|"rebuild SSG"| Docs["mikairo-docs (Vercel)"]

    Public["/api/v1/public/* (GET only, cached)"] --> Selectors["catalog/selectors/"]
    Selectors --> DB
    Selectors --> Settings["Django settings (read-only)"]

    Page -->|"build-time GET (+ fallback)"| Public
    Docs -->|"build-time GET (+ fallback)"| Public
    Front["mikairo-front (PWA)"] -->|"runtime GET"| Public
```

- **Source of truth:** PostgreSQL inside `mikairo-back`. Each product stays
  autonomous: if Lúmina OS is unavailable, the public catalog, landing, guide
  and PWA continue working without interruption.
- **Public read surface (`/api/v1/public/`):** unauthenticated, read-only
  (`GET`), cacheable with `ETag` and `Cache-Control`, rate-limited (`anon`
  throttle). Never exposes internal IDs, operational metrics or user data.
- **Internal write surface (`/internal/catalog/v1/`):** reachable only over the
  private Docker network (`INTERNAL_NETWORK` / `INTERNAL_SUBNET` on Nginx port
  8081, same hop header and fail-closed JWT + single-use `jti` verification as
  ADR 0015). Blocked with `404` on public hostnames. Every write is recorded in
  `InternalAccessLog` (or `AuditLog`).
- **Admin fallback:** the same models are registered in Django Admin (private
  network / SSH tunnel only) so the operator can manage the catalog before
  Lúmina OS ships its catalog UI.
- **Static site invalidation:** on any catalog write (from Lúmina OS or Admin),
  a Celery task enqueued via `transaction.on_commit` calls the configured
  Vercel Deploy Hooks (`CATALOG_REBUILD_WEBHOOK_URLS`, debounced) to regenerate
  `mikairo-page` and `mikairo-docs` automatically.

### 2. Resource design

Resource-oriented endpoints (instead of a single monolithic payload) so Lúmina
OS can validate, audit and patch each resource cleanly, and each consumer can
fetch only what it needs with independent `ETag` caching:

| Resource | Public read (`GET`) | Internal write (Lúmina OS) | Storage |
|---|---|---|---|
| `product` | `/api/v1/public/product` | `GET`, `PATCH /internal/catalog/v1/product` | DB singleton |
| `features` | `/api/v1/public/features`, `/{code}` | `GET`, `POST`, `PATCH`, `DELETE /internal/catalog/v1/features[/{code}]` | DB collection |
| `plans` | `/api/v1/public/plans`, `/{code}` | `GET`, `POST`, `PATCH`, `DELETE /internal/catalog/v1/plans[/{code}]` | DB collection |
| `faqs` | `/api/v1/public/faqs`, `/{code}` | `GET`, `POST`, `PATCH`, `DELETE /internal/catalog/v1/faqs[/{code}]` | DB collection |
| `parameters` | `/api/v1/public/parameters` | None (read-only from backend settings) | Settings |

#### What stays out of the catalog

Purely editorial or single-site content (founder story, landing pains copy,
legal templates, step-by-step MDX guides) stays in each repository. Only
structured facts shared across two or more surfaces belong in the catalog.

### 3. Bilingual strategy (`es` and `en`)

- **Storage and internal write:** every localized text field is stored and
  edited as a JSON object with explicit locale keys:
  `{"es": "...", "en": "..."}`. Both `es` and `en` are required on write so
  neither language drifts behind.
- **Public read:**
  - Without `?lang` (default): returns the full `{"es": "...", "en": "..."}`
    object. This allows Astro SSG (`mikairo-page`, `mikairo-docs`) to build
    both `/es/` and `/en/` from a single fetch per resource.
  - With `?lang=es` or `?lang=en`: resolves every localized field to a plain
    string in that language (convenient for runtime clients like
    `mikairo-front`). Invalid `lang` values answer `400` (RFC 9457).

### 4. Key data modeling rules

- **Stable business keys (`code`):** `features`, `plans` and `faqs` are
  addressed by lowercase slug `code` (`^[a-z0-9]+(?:_[a-z0-9]+)*$`), while
  keeping UUID primary keys internally per backend conventions.
- **Money as decimal strings:** `amount` and `launch_amount` are stored as
  `DecimalField(10, 2)` and serialized as strings (`"19900.00"`), paired with
  ISO 4217 `currency` (`COP`, `USD`) and `interval` (`month`, `year`,
  `one_time`). Floats are never used.
- **Structured `plans.limits`:** stored as an ordered list of typed items
  (`key`, `value`, `value_type` in `integer | boolean | string`, bilingual
  `label`), where `value: null` means unlimited. This avoids schema migrations
  whenever a new product limit is introduced while keeping labels
  self-describing for landing and docs, and usable by backend enforcement in
  later phases.
- **Surface targeting:** `faqs` carry `surfaces` (`landing`, `docs`) and
  `features` carry `is_highlighted` and `status` (`available`, `beta`,
  `coming_soon`, `deprecated`) so each consumer filters cleanly without
  duplicating records.
- **Announcement banner:** optional nullable `announcement` block inside
  `product` (`is_active`, bilingual `text`, optional `cta_label` and `cta_url`)
  for coordinated launch or waitlist notices.
- **Product name rule:** `product.name` defaults from `settings.APP_NAME` when
  empty; no hardcoded product name in code.
- **Contract-first:** the full OpenAPI 3.1 contract lives in
  `contract/catalog/v1/openapi.yaml` (with `SHA256SUMS`), tested separately
  from the authenticated app schema in `contract/openapi.yaml`.

### 5. Consumer integration pattern (Vercel / Astro)

- `mikairo-page` and `mikairo-docs` remain static Astro sites on **Vercel**
  (no Docker required).
- At build time, they fetch `/api/v1/public/{product,features,plans,faqs,parameters}`
  in parallel using `CATALOG_API_BASE_URL`.
- Each consumer keeps a typed local snapshot/fallback so local development and
  builds without network access still succeed; production builds fail or warn
  explicitly if the live fetch fails depending on `CATALOG_STRICT=true`.
- CORS on `/api/v1/public/*` is restricted to `CORS_ALLOWED_ORIGINS` (or
  unneeded when consumed strictly at build time).

## Consequences

- **Single source of truth** for plans, prices, features, value proposition,
  FAQs and public parameters across `mikairo-page`, `mikairo-docs` and
  `mikairo-front`.
- **Reusable across Lúmina W:** TerraCore and okroot can adopt the exact same
  `catalog` app pattern and `/internal/catalog/v1/` contract so Lúmina OS
  manages all company products through one unified interface.
- **No extra infrastructure:** no headless CMS service, no Docker containers
  for Astro sites, and no runtime dependency on Lúmina OS for public traffic.
- **Operational note:** catalog writes must remain idempotent and debounced
  before calling Vercel Deploy Hooks so batch edits in Lúmina OS trigger one
  rebuild rather than one per field.

## Alternatives considered

- **Centralizing the catalog DB in Lúmina OS:** simplifies multi-product
  editing, but couples every product's landing, docs and app to Lúmina OS
  availability and separates product-owned engine parameters (`parameters`,
  plan enforcement limits) from the product backend.
- **Static YAML/JSON files in git:** zero database overhead, but requires a
  code PR and backend deploy for every price, announcement or FAQ change and
  prevents non-developer editing from Lúmina OS.
- **Single aggregated endpoint only:** reduces build-time HTTP calls from 5 to
  1, but makes partial writes, per-resource validation, auditing and
  independent `ETag` caching worse. Parallel fetches at build time remove the
  latency concern.
