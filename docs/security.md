# Backend security rules

Last updated: 02-12-2026

The rules from `mikairo-docs/docs/security/security-requirements.md` (SR-n)
that the backend implements, written as rules for whoever writes the code,
and how each one is met today. Threats are in
`mikairo-docs/docs/security/threat-model.md`.

## Critical rules

1. **User scoping (SR-1).** Every queryset of user data starts from
   `request.user` (`core.permissions.OwnerScopedMixin`). An object of another
   user answers 404, never 403.
2. **No client-supplied ownership (SR-2).** `user` is never read from the
   body, query or URL. Serializers list writable fields explicitly; ids,
   `change_seq`, results, coins and streaks are read-only.
3. **Sessions and CSRF (SR-4, SR-5).** django-allauth headless, session
   cookies `httpOnly`, `Secure`, `SameSite=Lax`; CSRF enforced on every unsafe
   method; password change and deletion end the other sessions (SR-8).
4. **Passwords and tokens (SR-3, SR-6).** Argon2id; minimum 12 characters;
   verification (24 h) and recovery (1 h) keys single use; responses never
   reveal whether an email exists.
5. **Rate limiting (SR-7).** allauth rate limits plus a progressive lockout on
   login; DRF scopes on every endpoint; `429 rate_limited` with `Retry-After`.
   Anonymous clients are counted by the last `X-Forwarded-For` hop, the one
   nginx appends (`NUM_PROXIES = 1`), so a forged header does not escape the
   limits; behind Cloudflare nginx restores the visitor's address only from
   Cloudflare's ranges (`docs/deployment.md`, "Behind Cloudflare").
6. **OAuth (SR-10).** PKCE, signed single-use `state`, exact redirect URI,
   minimal scopes (`openid email profile` for sign-in; `calendar.readonly`
   for the calendar module).
7. **Tokens at rest (SR-11).** `MultiFernet` with `CALENDAR_TOKEN_KEYS`
   (newest first) and a rotation helper; tokens never serialized, logged or
   sent to the client.
8. **Logging hygiene (SR-12).** JSON logs through `core.logging.ScrubFilter`:
   secret-looking keys redacted, emails masked; no request bodies logged.
9. **Audit (SR-13).** `core.audit.record` writes `AuditLog` with HMAC hashes
   of IP and user agent, never content.
10. **Errors (SR-19).** RFC 9457 problems from one handler; no stack traces;
    `DEBUG` false outside local development.
11. **Fail closed.** Production settings refuse to start without
    `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS`,
    `AUDIT_HASH_KEY`, `ADMIN_URL_PATH` and `CALENDAR_TOKEN_KEYS`.
12. **Admin.** Django Admin at `ADMIN_URL_PATH`, `is_staff` only, network
    restricted by the proxy, strict CSP, `X-Frame-Options: DENY`.
    The OpenAPI reference (`/api/v1/schema/`, `/api/v1/docs/`,
    `/api/v1/redoc/`) is `is_staff` only too (session; `401` anonymous, `403`
    non-staff), publishes no `/internal/` path and loads no asset from a CDN
    (`docs/api.md`).
13. **Dependencies and secrets (SR-20, SR-21).** Pinned requirements,
    pip-audit and bandit blocking in CI, gitleaks on every PR, `.env` never
    committed.

## How each requirement of the brief is met

| Requirement | Implementation | Verified by |
|---|---|---|
| Session cookies `Secure`, `HttpOnly`, `SameSite=Lax`, CSRF | `config/settings/base.py` (`SESSION_COOKIE_*`, `CSRF_COOKIE_*`), `production.py` forces `Secure`; `GET /api/v1/auth/csrf` | `core/tests/test_security.py::test_session_cookie_flags`, `accounts/tests/test_auth_flows.py::TestCsrf` |
| CORS only for the frontend origin | `CORS_ALLOWED_ORIGINS` from the environment, credentials on, `/api/` only | `test_security.py::test_cors_allows_only_the_pwa_origin` |
| Owner permissions, anti-IDOR | `OwnerScopedMixin`, `get_object_or_404(..., user=request.user)`, selectors filtered by the user | A two-user test per module: export, categories, habits, logs, focus, notifications, reports, imports, dashboard, sync |
| OAuth tokens with MultiFernet, rotation | `core/crypto.py` | `test_security.py::test_multifernet_rotation` |
| Google login with PKCE and state | allauth provider settings `OAUTH_PKCE_ENABLED` | `test_auth_flows.py::TestGoogle` |
| Progressive login lockout | `accounts/adapters.py` (lock after every 5 failures, doubling up to 1 h) on top of allauth `login_failed` | `test_auth_flows.py::test_progressive_lockout_blocks_even_the_right_password` |
| Registration and recovery never reveal an email | `ACCOUNT_PREVENT_ENUMERATION`, `ACCOUNT_EMAIL_UNKNOWN_ACCOUNTS = False` | `test_existing_email_answers_like_a_new_one`, `test_unknown_email_gets_the_same_answer` |
| Strict input validation, text limits, `Decimal` | Explicit serializers with bounds; IANA timezone validator | `accounts/tests/test_me.py::test_invalid_values_answer_field_errors` |
| CSV formula injection neutralized | `accounts/services/export.py::neutralize` (exports) | `test_export.py::test_csv_cells_are_neutralized` |
| CSV import limits | `imports/services/jobs.py`: 1 MB, 500 rows, UTF-8 (BOM allowed), CSV content type, NUL bytes refused, exact header; the file is hashed and never stored; rows validated with the habit services; confirm in one transaction with `AuditLog` `import_confirm` | `imports/tests/test_imports.py` |
| Sync ownership and limits | `tracking/services/sync.py`: an id owned by another user answers `rejected` `not_found` without revealing it; `user` never read from the payload; at most 500 operations; `updated_at` clamped at 24 h ahead | `tracking/tests/test_sync.py` |
| Calendar tokens never leave the server | `integrations`: encrypted with `core.crypto`, excluded from every serializer, revoked on disconnect and on account deletion (which also breaks the habit links, R14, so a cancelled deletion never revives them) | `integrations/tests` |
| HSTS, nosniff, Referrer-Policy, admin CSP | `production.py` HSTS with preload; `SecurityHeadersMiddleware` | `test_security.py::test_security_headers` |
| `DEBUG` off and explicit `ALLOWED_HOSTS` in production | `production.py` fails closed | `test_security.py::test_production_settings_fail_closed`, `manage.py check --deploy` |
| Structured logs without personal data or tokens | `core/logging.py` | `test_security.py::test_logs_scrub_secrets_and_emails` |
| Internal commercial API for Lúmina OS (SR-27 to SR-30) | `commercial/authentication.py` (network layer by `INTERNAL_COMMERCIAL_EDGE`: `private-network` requires the `X-Kairo-Internal-Hop` header that only the private proxy server on `INTERNAL_SUBNET` sets and every public location clears, LW-STD-IPI ADR-013; `cloudflare-access` verifies the Access assertion; then a Lúmina OS JWT assertion: `kid`, audience, issuer, 60 s lifetime, single-use `jti` in the cache, fail closed if the cache is down), `commercial/views.py` (scopes, `internal` throttle per key, 5 s statement timeout, `GET`/`HEAD` only, `schema = None`, `no-store`, `InternalAccessLog` per request with its `request_id`; an unknown path or an unexpected error is still an internal problem), `commercial/problems.py` (`X-Request-ID` accepted only as a canonical UUID, otherwise a UUID4 is generated; echoed as `request_id` in every problem and as the `X-Request-ID` header; a `5xx` carries no `detail`), `commercial/selectors/` (allowlisted dicts, counts only), `production.py` fails closed, Nginx `location /internal/` and `templates/30-internal.conf.template` (port 8081, `deny INTERNAL_GATEWAY; allow INTERNAL_SUBNET; deny all`), parameters parsed strictly (ASCII digits, impossible dates and malformed cursors answer `400`, never `500`), `internal_api_report` (volume, error rate, `401`/`403`/`429`, p50 and p95 latency, slow requests, per-key counts, anomalies; exit 1 on an anomaly) | `commercial/tests/` (map below), `deploy/tests/run.sh` (proxy configuration) |
| AuditLog for sensitive actions | allauth signals and services call `core.audit.record` | `test_auth_flows.py` (login, failed login, logout, password change and reset), `test_me.py` (account delete), `test_restore.py` (account restore), `test_export.py` (data export) |
| Account deletion with reauthentication and confirmation | `accounts/services/deletion.py` | `test_me.py::TestDeleteMe` |
| Cancelling a deletion only after verified credentials, inside the grace period (SR-16) | `accounts/adapters.py::AccountAdapter.pre_login`; `accounts/services/restoration.py`: pending restore kept in the server session only, session key rotated when it is stored, bound to the user id and the `deleted_at` it was issued for, single use (popped before it is checked), 10 minutes (`ACCOUNT_RESTORE_WINDOW_SECONDS`), the user row locked while restoring, sign-in with a new session key; CSRF on `POST` and `DELETE /auth/restore`; throttle scope `account_restore`; `AuditLog` `account_restore` | `test_restore.py` (happy path, wrong password, expired, reused, other session, tampered, earlier deletion, purged, past `purge_after`, CSRF, rate limit, rotation) |
| Rate limits for login, signup, recovery, import, sync, general | allauth `ACCOUNT_RATE_LIMITS`; DRF scopes in `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]` | `test_export.py::test_export_rate_limit` |
| `Idempotency-Key` for operations with a cost | `core/idempotency.py` | `test_export.py` (required, replay, reused) |
| pip-audit and bandit in CI | `audit` job (shared-security-audit-python, both blocking) | CI |

## LW-STD-IPI conformance tests (section 17)

Where each check of the internal product integration standard runs. Tests
are under `backend/commercial/tests/`; `deploy/tests/run.sh` runs in the CI
`deploy-scripts` job.

| Check | Covered by |
|---|---|
| IPI-TEST-01 negative authentication matrix | `test_conformance.py`, on every endpoint and an unknown path: no token and user session (`test_no_token_and_user_session_are_refused_on_every_endpoint`), expired, wrong `aud`, wrong `iss`, unknown `kid`, tampered signature, foreign key, user-style JWT (`test_bad_assertions_are_refused_on_every_endpoint`), replayed `jti` (`test_replayed_jti_is_refused_on_every_endpoint`), revoked `kid` (`test_revoked_kid_is_refused_on_every_endpoint`), missing scope (`test_missing_scope_is_forbidden_on_every_scoped_endpoint`), `stg` assertion against the `prod` audience (`test_staging_assertion_is_refused_by_production`); edge layer in `test_api.py` (`test_private_network_requires_the_proxy_hop_header`, `test_cloudflare_access_assertion_is_required_when_configured`). Users have no JWT (session only, `HEADLESS_CLIENTS = ("browser",)`): the user JWT case is a token signed with `SECRET_KEY` |
| IPI-TEST-02 exact key sets | `test_contract.py::test_responses_match_the_contract`, `test_event_data_is_an_account_snapshot`, `test_problems_match_the_contract` |
| IPI-TEST-03 no `/internal/` in public schema or docs | `test_contract.py::test_internal_paths_are_not_in_the_public_schema`; served reference: `core/tests/test_api_reference.py::test_no_internal_path_is_published`, `test_internal_paths_are_dropped_even_if_the_contract_gains_one` |
| IPI-TEST-04 `405` with `Allow`, valid `Problem` bodies | `test_conformance.py::test_only_get_and_head_are_allowed_on_every_endpoint`, `test_contract.py::test_problems_match_the_contract` |
| IPI-TEST-05 network | `deploy/tests/run.sh`, "internal API network layer": public `/internal/` answers `404` without the Access assertion and never reaches the PWA, the hop header is cleared on public locations, the private server denies `INTERNAL_GATEWAY` before allowing only `INTERNAL_SUBNET`, publishes no host port and answers `404` outside `/internal/`, and the entrypoint loads it only with `INTERNAL_SUBNET` and `INTERNAL_GATEWAY` behind the edge. The shared edge's `404` on other public hostnames lives in the edge repository |
| IPI-TEST-06 pagination, `updated_since`, `cursor_expired` | `test_conformance.py::test_accounts_follow_updated_at_then_id_and_updated_since`, `test_api.py::test_accounts_page_with_cursor_and_filters`, `test_events_are_paged_up_to_the_watermark_and_expired_cursors_are_gone`, `test_activity.py::test_prune_respects_each_retention`; `test_pagination.py` (identical `updated_at` across page boundaries, a 60-account walk with no duplicate or omission, updates and inserts during a walk, `updated_since`, query count independent of the page size) |
| Parameter manipulation and minimization | `test_parameters.py` (malformed cursors, limits, instants and dates answer `400`; unknown parameters change nothing; restricted fields such as email never appear) |
| Access report | `test_access_report.py` (no traffic reports unknown rates, counts, percentiles, anomalies, no `jti` or request id in the output) |
| IPI-TEST-07 Lúmina OS roles and MFA | Not applicable: Lúmina OS side |
| IPI-TEST-08 outbox | `test_outbox.py` (one event per transition, rollback leaves none, `test_watermark_waits_for_a_concurrent_writer_and_sequences_commit_in_order`) |
| IPI-TEST-09 erasure | `test_outbox.py::test_purge_writes_erased_event_and_tombstone_and_nothing_personal`, `test_api.py::test_account_detail_and_tombstone`; payments not applicable (no billing yet: `/payments` answers an empty page) |
| IPI-TEST-10 contract checksum | `test_contract.py::test_contract_file_matches_its_checksum` |
| IPI-OBS-05 request correlation | `test_request_id.py` |

## Tests every endpoint needs

- 401 without a session.
- 404 for another user's object (two-user fixture).
- 403 on a CSRF-less unsafe request.
- Read-only fields ignored or rejected when sent.
- 429 for rate-limited scopes.
- The contract test green.
