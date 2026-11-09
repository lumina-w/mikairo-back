# Backend security rules

Last updated: 09-11-2026

The rules from `kairo-docs/docs/security/security-requirements.md` (SR-n)
that the backend implements, written as rules for whoever writes the code.
Threats are in `kairo-docs/docs/security/threat-model.md`.

## Critical rules

1. **User scoping (SR-1).** Every queryset of user data starts from
   `request.user` through the shared user-scoped manager. An object of another
   user answers 404, never 403.
2. **No client-supplied ownership (SR-2).** `user` is never read from the
   body, query or URL. Serializers list writable fields explicitly; ids,
   `server_seq`, `focus_seconds`, coins and evaluations are read-only.
3. **Sessions and CSRF (SR-4, SR-5).** django-allauth headless flow, session
   cookies `httpOnly`, `Secure`, `SameSite=Lax`; CSRF enforced on every unsafe
   method; session rotated on login; password change and deletion invalidate
   other sessions (SR-8).
4. **Passwords and tokens (SR-3, SR-6).** Argon2id; minimum 12 characters
   plus breached-password check; verification and recovery tokens single use,
   hashed, short-lived; responses never reveal whether an email exists.
5. **Rate limiting (SR-7).** Throttle scopes on every public endpoint and on
   sync, manual calendar sync, export and import; `429` with `Retry-After`.
6. **OAuth (SR-10).** PKCE, signed single-use `state` bound to the session,
   exact redirect URI, `calendar.readonly` only, scopes verified after the
   exchange; a grant with write scopes is refused.
7. **Tokens at rest (SR-11).** Authenticated encryption with
   `CALENDAR_TOKEN_ENCRYPTION_KEY`, key version stored per row, rotation task;
   tokens never serialized, logged or sent to the client.
8. **Logging hygiene (SR-12).** Structured logs with a denylist (tokens,
   passwords, cookies, emails, habit titles, notes, calendar titles); no
   request bodies at info level.
9. **Audit (SR-13).** `AuditEvent` for the actions listed in SR-13 with hashed
   IP and user agent, no content.
10. **Sync safety (threat model, offline sync).** Upsert by `(user,
    client_id)`; `updated_at` capped at `now + 24 h`; focus time recomputed
    from timestamps; coins only granted by the nightly job; batch size capped.
11. **Minimal calendar cache (SR-17).** Store only the fields listed in the
    ERD; never attendees, descriptions, locations or attachments.
12. **Errors (SR-19).** RFC 9457 problem details; no stack traces or internal
    identifiers outside local development; `DEBUG` false everywhere else.
13. **Fail closed.** A missing environment variable that a security check
    needs refuses the request or the startup; it never allows by default.
14. **Admin.** Django admin only for `is_staff`, reachable only from the VPS
    network; no tokens or password hashes rendered.
15. **Dependencies and secrets (SR-20, SR-21).** Pinned requirements,
    pip-audit blocking in CI, gitleaks on every PR, `.env` never committed.

## Tests every endpoint needs

- 401 without a session.
- 404 for another user's object (two-user fixture).
- 403 on a CSRF-less unsafe request.
- Read-only fields ignored or rejected when sent.
- 429 for rate-limited scopes.

## Mapping

The table mapping each SR to its test or CI check is created with the first
code PR and kept in this file.
