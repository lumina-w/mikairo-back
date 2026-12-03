# Internal commercial contract (vendored)

`v1/openapi.yaml` is a byte-identical copy of
`contracts/internal-commercial/v1/openapi.yaml` in `lumina-w/dev-standards`
at tag `v0.7.3` (contract 1.0.2, Internal Product Integration Standard
1.0.2). Never edit it here: change it in `dev-standards`, release a tag, then
copy both files into this folder in the PR that implements the change.

`backend/commercial/tests/test_contract.py` checks the checksum in
`v1/SHA256SUMS` and that every response of the internal API has exactly the
properties of its contract schema. Mikairo's profile of the contract
(capabilities, mapping, activity definitions) is
`docs/api/internal-commercial.md` in `lumina-w/mikairo-docs`.
