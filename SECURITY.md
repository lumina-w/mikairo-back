# Security policy

## Reporting a vulnerability

If you find a vulnerability in Kairo, **do not open a public issue**.

Preferred channel: **GitHub Private Vulnerability Reporting**. In the
**Security** tab of the repository, use "Report a vulnerability". This requires
the option to be enabled in `Settings -> Code security -> Private vulnerability
reporting`.

Alternative: write to `SUPPORT_EMAIL` once it exists
(`kairo-docs/docs/VARIABLES.md`); until then, use the contact channel of
Lúmina W at https://luminaw.co. Include a description and impact, steps to
reproduce (a proof of concept if possible) and the affected commit or version.

We acknowledge reports within a reasonable time and keep the reporter informed
until the fix lands.

## Scope of this repository

The Django REST API and the Celery workers (no code yet). Areas of interest
once code exists:

- Authentication, sessions, CSRF and account recovery.
- Per-user data isolation (any way to read or change another user's data).
- The offline sync endpoints (`/api/v1/sync/`).
- Google OAuth flows and the storage of calendar tokens.
- Export and account deletion.
- Secrets or real configuration values committed by mistake.

## Principles

Backend rules: [`docs/security.md`](docs/security.md). Product-wide
requirements and threat model: `kairo-docs/docs/security/`.
