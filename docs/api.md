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
- Implemented so far: `/health`, `/meta/enums`, `/auth/csrf`, the allauth
  headless auth endpoints, `/me` (GET, PATCH, DELETE), `/me/export`,
  `/me/exports/{id}`, `/categories`, `/categories/{id}`, `/habits`,
  `/habits/{id}` with `archive`, `unarchive`, `stats`, `history` and
  `reminders`, `/reminders/{id}`, `/logs`, `/logs/{id}`.
