# 0017. Technical profile stored in the catalog and edited from Lúmina OS

- Status: Accepted (owner decision, 04-12-2026)
- Date: 04-12-2026
- Scope: `mikairo-back` (reference pattern for other Lúmina W products)

## Context

Lúmina OS shows each product's full picture: commercial status, where every
surface lives in each environment (landing, app, API, API reference, product
guide, Storybook, admin), repositories, stack, tools, component library,
reference clients and links. Until now the commercial status, the per
environment URLs, clients and links came from `PRODUCT_PROFILE_*` environment
variables served on `/internal/commercial/v1/profile`. Changing one meant
editing the server's env file and restarting the API, and the variables could
not hold the rest of the technical map. A few product values were also written
in code as model or selector defaults.

The owner wants one place to keep all of it, with no value in code and no
deploy or restart when something changes.

## Decision

1. A singleton `ProductTechnicalProfile` in the `catalog` app stores the
   commercial status (`commercial_status`, `in_production`, `launched_on`) and
   the technical map as validated JSON lists: `surfaces` (environment, kind,
   URL, provider, service, internal port, health URL, repository),
   `repositories`, `stack` (layer, category, name, version; tools and the
   component library are stack items), `clients` and `links`.
2. `/internal/catalog/v1/technical` serves it (`GET`, scope `catalog:read`) and
   updates it (`PATCH`, scope `catalog:write`, `If-Unmodified-Since`, change
   log). Each list given replaces the stored one; codes are unique per list and
   every `repository` reference must name a repository of the result. Contract
   `contract/catalog/v1/openapi.yaml` 1.1.0. Lúmina OS is the editor.
3. The response adds `runtime`: Python, Django, Django REST framework and
   PostgreSQL versions the backend reads from itself, so nobody types them.
4. `/internal/commercial/v1/profile` keeps its contract (1.1.0) but builds every
   value from `ProductProfile` and `ProductTechnicalProfile`. The
   `PRODUCT_PROFILE_*` variables and the `commercial.E001` check are removed:
   values are validated when written.
5. No product value stays in code: `ProductProfile.slug`, `docs_url` and
   `support_email` lose their model defaults, and `CATALOG_PRODUCT_SLUG` and
   `CATALOG_DOCS_URL` become required settings, used only when the product
   record is first created.
6. `manage.py import_technical_profile <file>` loads a first version from a
   JSON file on the server with the same validation. The file names hosts and
   ports, so it is never committed.

## Consequences

- A change in the technical map is a write from Lúmina OS: no env edit, no
  restart, no deploy.
- The technical map is internal only: nothing of it reaches `/api/v1/public/*`.
- Environment variables keep only secrets, connections and switches.
- Deployments must set `CATALOG_PRODUCT_SLUG` and `CATALOG_DOCS_URL` before
  this version starts.
