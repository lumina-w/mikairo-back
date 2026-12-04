# API contract (vendored)

`openapi.yaml` is a byte-identical copy of `docs/api/openapi.yaml` in
`lumina-w/mikairo-docs`, the approved contract (ADR 0012). Never edit it here:
change it in `mikairo-docs` first, then copy it into this folder in the PR that
implements the change.

`backend/core/reference/openapi.yaml` is a second byte-identical copy: it is
the reference served at `/api/v1/schema/` (the image is built from `backend/`,
which does not contain this folder). Refresh both together;
`backend/core/tests/test_api_reference.py` fails when they differ.

`backend/core/tests/test_contract.py` compares the schema drf-spectacular
generates with this file:

- Every operation the backend serves (allauth headless excluded) must exist in
  the contract with the same parameters, request body and 2xx responses
  (properties, required fields, types, enums and nullability).
- Contract operations the backend does not serve yet are reported as pending.
  The test becomes strict on completeness with `CONTRACT_REQUIRE_COMPLETE=1`,
  which the last module of the MVP turns on in CI.

Source: `lumina-w/mikairo-docs` branch `docs/deletion-cancel-and-consent` (SHA-256 of the file in
`SHA256SUMS`).
