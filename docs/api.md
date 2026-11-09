# API

Last updated: 09-11-2026

The API contract of Kairo is designed in `kairo-docs`, which is the single
source of truth. This repository implements it and never keeps a second copy.

| Document | Location |
|---|---|
| Conventions (versioning `/api/v1/`, session auth and CSRF, cursor pagination, RFC 9457 errors, rate limiting, idempotency) | [`kairo-docs/docs/api/README.md`](https://github.com/lumina-w/kairo-docs/blob/main/docs/api/README.md) |
| OpenAPI 3.1 design document | [`kairo-docs/docs/api/openapi.yaml`](https://github.com/lumina-w/kairo-docs/blob/main/docs/api/openapi.yaml) |
| Readable reference by resource | [`kairo-docs/docs/api/endpoints.md`](https://github.com/lumina-w/kairo-docs/blob/main/docs/api/endpoints.md) |
| Sync protocol | [`kairo-docs/docs/architecture/offline-sync.md`](https://github.com/lumina-w/kairo-docs/blob/main/docs/architecture/offline-sync.md) |

Links point at `main`, which only receives content promoted through
`dev -> stg -> main`, so they always show the reviewed design.

## Rules for this repository

- An endpoint is designed in `openapi.yaml` before it is implemented, in a
  `kairo-docs` PR that lands first or together.
- The implementation generates its own schema (for example with
  drf-spectacular) for contract tests only; it is compared with the design
  document in CI and never published as the source of truth.
- The generated schema and interactive docs are not public: staff only,
  restricted by network.
- No endpoint exists yet.
